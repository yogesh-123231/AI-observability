"""AI log-analysis agent (the "LLM server" of the architecture).

- Tails every service log file (slave1.log, slave2.log, ...) continuously, from startup.
- Detects ERROR / WARNING lines and keeps the latest metrics of each service.
- Batches anomalies per service and asks the LLM (LangChain + Groq) for a root cause analysis,
  with a cooldown and an hourly budget so the free Groq tier is not exhausted.
- Falls back to a rule-based analysis if the LLM is unavailable.
- Publishes every analysis to:
    * logs/ai_analysis.log (one JSON object per line -> Loki -> Grafana panel)
    * WebSocket  ws://localhost:8002/ws  (agentrun.py and the web page receive it live)
    * REST       GET /analyses
    * Prometheus metrics at /metrics
    * a live web page at http://localhost:8002
"""

import ast
import asyncio
import collections
import json
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel

from common import BASE_DIR, LOG_DIR, setup_logger
import fallback
from pipeline import GROQ_MODEL, init_pipeline

logger = setup_logger("agent")

WATCH_SERVICES = [s.strip() for s in (os.getenv("WATCH_SERVICES") or "slave1,slave2").split(",") if s.strip()]
TRIGGER_LEVELS = {s.strip().upper() for s in (os.getenv("TRIGGER_LEVELS") or "ERROR,WARNING").split(",")}
COOLDOWN = float(os.getenv("ANALYSIS_COOLDOWN_SECONDS", "120"))
MAX_LLM_PER_HOUR = int(os.getenv("MAX_LLM_CALLS_PER_HOUR", "20"))
CODE_CONTEXT_CHARS = int(os.getenv("CODE_CONTEXT_CHARS", "4000"))
CODE_DIR = os.getenv("CODE_DIR") or BASE_DIR
ANALYSIS_FILE = os.path.join(LOG_DIR, "ai_analysis.log")
POLL_INTERVAL = 1.0

LINE_RE = re.compile(r"^\S+ \S+ - (?P<level>[A-Z]+) - (?P<msg>.*)$")
METRIC_PATTERNS = {
    "cpu_usage": re.compile(r"CPU Usage: ([\d.]+)"),
    "memory_usage": re.compile(r"Memory Usage: ([\d.]+)"),
    "response_time": re.compile(r"Response Time: ([\d.]+)"),
    "error_rate": re.compile(r"Error Rate: ([\d.]+)"),
    "db_query_time": re.compile(r"DB Query Time: ([\d.]+)"),
    "throughput": re.compile(r"Throughput: ([\d.]+)"),
}
SEVERITY_VALUE = {"low": 1, "medium": 2, "high": 3}
REQUIRED_KEYS = [
    "Root Cause", "Severity Level", "Affected Services", "Metrics Analysis", "Log Analysis",
    "Performance Comparison", "Recommended Solution", "Next Steps",
]

# Prometheus metrics of the agent itself
ANOMALIES = Counter("ai_anomalies_detected_total", "ERROR/WARNING log lines detected", ["service", "level"])
ANALYSES = Counter("ai_analyses_total", "Analyses produced", ["service", "severity", "source"])
LLM_LATENCY = Histogram("ai_llm_latency_seconds", "LLM inference latency", buckets=(0.5, 1, 2, 3, 5, 8, 13, 20, 45))
LAST_SEVERITY = Gauge("ai_last_severity", "Severity of the last analysis (1=Low, 2=Medium, 3=High)", ["service"])


class ServiceState:
    def __init__(self, name: str):
        self.name = name
        self.path = os.path.join(LOG_DIR, f"{name}.log")
        self.position = None  # set on first poll (start from end of file)
        self.metrics = {k: None for k in METRIC_PATTERNS}
        self.pending = collections.deque(maxlen=30)
        self.last_analysis = 0.0
        self.running = False


class Agent:
    def __init__(self):
        self.chain = init_pipeline()
        self.services = {name: ServiceState(name) for name in WATCH_SERVICES}
        self.history = collections.deque(maxlen=50)
        self.clients = set()
        self.llm_calls = collections.deque()
        self.task = None

    # ---------- log tailing ----------
    def _read_new_lines(self, svc: ServiceState):
        if not os.path.exists(svc.path):
            return []
        size = os.path.getsize(svc.path)
        if svc.position is None:
            svc.position = size  # ignore history that existed before the agent started
            return []
        if size < svc.position:  # file truncated / rotated
            svc.position = 0
        if size == svc.position:
            return []
        with open(svc.path, "r", encoding="utf-8", errors="replace") as fh:
            fh.seek(svc.position)
            data = fh.read()
        # only consume complete lines
        last_newline = data.rfind("\n")
        if last_newline == -1:
            return []
        svc.position += len(data[: last_newline + 1].encode("utf-8"))
        return data[: last_newline + 1].splitlines()

    def _process_line(self, svc: ServiceState, line: str):
        for key, pattern in METRIC_PATTERNS.items():
            m = pattern.search(line)
            if m:
                try:
                    svc.metrics[key] = round(float(m.group(1).rstrip(".")), 3)
                except ValueError:
                    pass
        m = LINE_RE.match(line)
        if m and m["level"] in TRIGGER_LEVELS:
            svc.pending.append(line.strip())
            ANOMALIES.labels(svc.name, m["level"]).inc()

    async def run(self):
        logger.info(
            f"Agent watching {', '.join(s.path for s in self.services.values())} | "
            f"LLM: {'Groq ' + GROQ_MODEL if self.chain else 'DISABLED (no GROQ_API_KEY) - using rule-based analysis'} | "
            f"cooldown {COOLDOWN}s, max {MAX_LLM_PER_HOUR} LLM calls/hour"
        )
        while True:
            try:
                for svc in self.services.values():
                    for line in self._read_new_lines(svc):
                        self._process_line(svc, line)
                    now = time.time()
                    if svc.pending and not svc.running and now - svc.last_analysis >= COOLDOWN:
                        lines = list(svc.pending)
                        svc.pending.clear()
                        svc.last_analysis = now
                        svc.running = True
                        asyncio.create_task(self._analyse_and_publish(svc, lines, dict(svc.metrics)))
            except Exception as exc:
                logger.error(f"Agent loop error: {exc!r}")
            await asyncio.sleep(POLL_INTERVAL)

    # ---------- analysis ----------
    def _llm_budget_available(self) -> bool:
        now = time.time()
        while self.llm_calls and now - self.llm_calls[0] > 3600:
            self.llm_calls.popleft()
        return len(self.llm_calls) < MAX_LLM_PER_HOUR

    def _code_context(self, service: str, lines: list) -> str:
        """Source code for the LLM: endpoints named in the anomalous logs first, then the rest of the file."""
        path = os.path.join(CODE_DIR, f"{service}.py")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                code = fh.read()
        except OSError:
            return "Source code not available."
        if len(code) <= CODE_CONTEXT_CHARS:
            return code

        mentioned = set(re.findall(r"(/[A-Za-z_]\w*)", " ".join(lines)))
        relevant = []
        try:
            tree = ast.parse(code)
            src_lines = code.splitlines()
            for node in tree.body:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                routes = [
                    d.args[0].value for d in node.decorator_list
                    if isinstance(d, ast.Call) and d.args and isinstance(d.args[0], ast.Constant)
                ]
                if any(r in mentioned for r in routes):
                    start = min([d.lineno for d in node.decorator_list] + [node.lineno]) - 1
                    relevant.append("\n".join(src_lines[start : node.end_lineno]))
        except SyntaxError:
            pass

        header = "# --- endpoints mentioned in the logs ---\n" + "\n\n".join(relevant) if relevant else ""
        budget = max(CODE_CONTEXT_CHARS - len(header), 1000)
        rest = code if len(code) <= budget else code[:budget] + "\n# ... (truncated)"
        return (header + "\n\n# --- full module (may be truncated) ---\n" + rest) if header else rest

    @staticmethod
    def _parse_json(text: str) -> dict:
        cleaned = text.replace("```json", "").replace("```", "").strip()
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end == -1:
            raise ValueError("no JSON object in LLM response")
        return json.loads(cleaned[start : end + 1])

    async def analyse(self, service: str, lines: list, metrics: dict):
        """Returns (analysis_dict, source_string)."""
        if self.chain is None:
            return fallback.analyse(service, lines, metrics), "rule-based (no GROQ_API_KEY)"
        if not self._llm_budget_available():
            return fallback.analyse(service, lines, metrics), "rule-based (hourly LLM budget reached)"

        inputs = {
            "service": service,
            "logs": "\n".join(lines[-15:]),
            "cpu_usage": metrics.get("cpu_usage"),
            "memory_usage": metrics.get("memory_usage"),
            "response_time": metrics.get("response_time"),
            "error_rate": metrics.get("error_rate"),
            "db_query_time": metrics.get("db_query_time"),
            "throughput": metrics.get("throughput"),
            "code_context": self._code_context(service, lines),
        }
        self.llm_calls.append(time.time())
        started = time.perf_counter()
        try:
            response = await asyncio.wait_for(asyncio.to_thread(self.chain.invoke, inputs), timeout=60)
            LLM_LATENCY.observe(time.perf_counter() - started)
            result = self._parse_json(response.content)
            missing = [k for k in REQUIRED_KEYS if k not in result]
            if missing:
                fb = fallback.analyse(service, lines, metrics)
                for k in missing:
                    result[k] = fb[k]
            return result, f"llm ({GROQ_MODEL})"
        except Exception as exc:
            msg = str(exc).replace("\n", " ")[:200]
            logger.warning(f"LLM analysis failed for {service}, using rule-based fallback: {type(exc).__name__}: {msg}")
            return fallback.analyse(service, lines, metrics), f"rule-based (LLM error: {type(exc).__name__})"

    async def _analyse_and_publish(self, svc: ServiceState, lines: list, metrics: dict):
        try:
            analysis, source = await self.analyse(svc.name, lines, metrics)
            await self.publish(svc.name, analysis, source, len(lines))
        except Exception as exc:
            logger.error(f"Failed to analyse {svc.name}: {exc!r}")
        finally:
            svc.running = False

    async def publish(self, service: str, analysis: dict, source: str, trigger_count: int) -> dict:
        severity = str(analysis.get("Severity Level", "Unknown")).strip().capitalize()
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "service": service,
            "severity": severity,
            "root_cause": analysis.get("Root Cause", ""),
            "source": source,
            "anomalies_in_batch": trigger_count,
            "analysis": analysis,
        }
        with open(ANALYSIS_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")

        ANALYSES.labels(service, severity, source.split(" ")[0]).inc()
        LAST_SEVERITY.labels(service).set(SEVERITY_VALUE.get(severity.lower(), 0))
        self.history.append(record)
        logger.info(f"AI analysis for {service} [{severity}] via {source}: {record['root_cause']}")
        await self.broadcast({"type": "analysis", **record})
        return record

    # ---------- websocket ----------
    async def broadcast(self, message: dict):
        payload = json.dumps(message, default=str)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


agent = Agent()


@asynccontextmanager
async def lifespan(app: FastAPI):
    agent.task = asyncio.create_task(agent.run())
    yield
    agent.task.cancel()


app = FastAPI(title="AI Log Analysis Agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


class ManualRequest(BaseModel):
    service: str = "manual"
    logs: str


@app.get("/")
def index():
    return FileResponse(os.path.join(BASE_DIR, "static", "index.html"))


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "llm_enabled": agent.chain is not None,
        "model": GROQ_MODEL if agent.chain else None,
        "watching": [s.path for s in agent.services.values()],
        "llm_calls_last_hour": len(agent.llm_calls),
        "analyses_in_memory": len(agent.history),
    }


@app.get("/analyses")
def analyses(limit: int = 10):
    return list(agent.history)[-limit:][::-1]


@app.post("/analyze")
async def analyze_now(req: ManualRequest):
    """Analyse pasted log lines immediately (bypasses the cooldown, still counts towards the budget)."""
    lines = [l for l in req.logs.splitlines() if l.strip()]
    svc = agent.services.get(req.service)
    metrics = dict(svc.metrics) if svc else {}
    analysis, source = await agent.analyse(req.service, lines, metrics)
    return await agent.publish(req.service, analysis, source, len(lines))


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    agent.clients.add(websocket)
    logger.info(f"WebSocket client connected ({len(agent.clients)} total)")
    try:
        await websocket.send_text(json.dumps({"type": "history", "items": list(agent.history)[-10:]}, default=str))
        while True:
            await websocket.receive_text()  # keep the connection open; clients may send pings
    except WebSocketDisconnect:
        pass
    finally:
        agent.clients.discard(websocket)
        logger.info(f"WebSocket client disconnected ({len(agent.clients)} total)")
