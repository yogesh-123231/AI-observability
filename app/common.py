"""Shared helpers for the monitored services (slave1 / slave2).

- Structured file logging that Loki (via Promtail) and the AI agent both read.
- Prometheus gauges with the same metric names as the original project
  (cpu_usage_slave1, response_time_slave2, ...).
- An HTTP middleware that measures every request, logs a "Metrics updated" line,
  and emits WARNING lines for slow responses / high CPU.
"""

import asyncio
import collections
import logging
import os
import sys
import time

import asyncpg
import psutil
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from prometheus_client import Gauge

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, "..", ".env"))

LOG_DIR = os.getenv("LOG_DIR") or os.path.join(BASE_DIR, "..", "logs")
SLOW_THRESHOLD = float(os.getenv("SLOW_THRESHOLD_SECONDS", "2.0"))
DB_SLOW_THRESHOLD = float(os.getenv("DB_SLOW_THRESHOLD_SECONDS", "1.5"))
CPU_WARNING = float(os.getenv("CPU_WARNING_PERCENT", "85"))
DATABASE_URL = os.getenv("DATABASE_URL") or "postgresql://observability:observability@localhost:5432/observability"
REDIS_URL = os.getenv("REDIS_URL") or "redis://localhost:6379/0"

# Requests to these paths are not counted (Prometheus scrapes / Docker health checks).
IGNORED_PATHS = {"/metrics", "/health", "/favicon.ico"}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sample_data (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    value INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
"""


def setup_logger(name: str) -> logging.Logger:
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    file_handler = logging.FileHandler(os.path.join(LOG_DIR, f"{name}.log"), encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger


class ServiceMetrics:
    """Prometheus gauges + the in-process counters behind them."""

    def __init__(self, service: str):
        self.cpu = Gauge(f"cpu_usage_{service}", "CPU Usage Percentage")
        self.memory = Gauge(f"memory_usage_{service}", "Memory Usage Percentage")
        self.response_time = Gauge(f"response_time_{service}", "Last API Response Time (seconds)")
        self.error_rate = Gauge(f"error_rate_{service}", "Percentage of Failed Requests (5xx)")
        self.throughput = Gauge(f"throughput_{service}", "Requests per Second (10s window)")
        self.db_query_time = Gauge(f"db_query_time_{service}", "Last Database Query Time (seconds)")
        self.total = 0
        self.errors = 0
        self._window = collections.deque()
        self.last_db_time = 0.0

    def set_db_time(self, seconds: float):
        self.last_db_time = seconds
        self.db_query_time.set(seconds)

    def record(self, response_time: float, is_error: bool) -> dict:
        now = time.time()
        self.total += 1
        if is_error:
            self.errors += 1
        self._window.append(now)
        while self._window and now - self._window[0] > 10:
            self._window.popleft()

        snapshot = {
            "cpu": psutil.cpu_percent(),
            "memory": psutil.virtual_memory().percent,
            "response_time": response_time,
            "error_rate": (self.errors / self.total) * 100,
            "throughput": len(self._window) / 10.0,
            "db_query_time": self.last_db_time,
        }
        self.cpu.set(snapshot["cpu"])
        self.memory.set(snapshot["memory"])
        self.response_time.set(response_time)
        self.error_rate.set(snapshot["error_rate"])
        self.throughput.set(snapshot["throughput"])
        return snapshot


def install_metrics_middleware(app: FastAPI, logger: logging.Logger, metrics: ServiceMetrics):
    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        path = request.url.path
        if path in IGNORED_PATHS:
            return await call_next(request)

        start = time.perf_counter()
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception as exc:  # unhandled exception inside an endpoint
            logger.error(f"Unhandled exception on {request.method} {path}: {exc!r}")
            response = JSONResponse({"detail": "Internal Server Error"}, status_code=500)
            status = 500
        elapsed = time.perf_counter() - start

        m = metrics.record(elapsed, status >= 500)
        logger.info(
            f"Metrics updated - Endpoint: {request.method} {path}, Status: {status}, "
            f"CPU Usage: {m['cpu']:.1f}%, Memory Usage: {m['memory']:.1f}%, "
            f"Response Time: {elapsed:.3f}s, Error Rate: {m['error_rate']:.2f}%, "
            f"Throughput: {m['throughput']:.2f} req/s, DB Query Time: {m['db_query_time']:.3f}s"
        )
        if elapsed > SLOW_THRESHOLD:
            logger.warning(f"Response time exceeded threshold ({SLOW_THRESHOLD}s) on {path}: {elapsed:.2f}s")
        if m["cpu"] > CPU_WARNING:
            logger.warning(f"High CPU usage detected: {m['cpu']:.1f}% (threshold {CPU_WARNING}%)")
        return response


async def wait_for_database(logger: logging.Logger, attempts: int = 30):
    """Retry until Postgres accepts connections, then make sure the table exists."""
    for attempt in range(1, attempts + 1):
        try:
            conn = await asyncpg.connect(DATABASE_URL, timeout=5)
            try:
                await conn.execute(SCHEMA_SQL)
            finally:
                await conn.close()
            logger.info("Database connection OK, schema ready.")
            return
        except Exception as exc:
            logger.warning(f"Database not ready (attempt {attempt}/{attempts}): {exc}")
            await asyncio.sleep(2)
    logger.error("Could not connect to the database. Check DATABASE_URL.")
