"""Rule-based analysis used when the LLM is unavailable (no key, rate limit, network error).

It returns the same JSON structure as the LLM so the dashboard, WebSocket clients
and Grafana panels keep working during a demo even without internet.
"""

import re

LOG_RE = re.compile(r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),?\d* - (?P<level>[A-Z]+) - (?P<msg>.*)$")

RULES = [
    {
        "match": ("database query took too long", "db query", "pg_sleep", "report query"),
        "cause": "Slow database queries are increasing request latency.",
        "component": "Database (PostgreSQL)",
        "fix": [
            "Add indexes for the columns used in WHERE / ORDER BY clauses",
            "Run EXPLAIN ANALYZE on the slow report query and optimise it",
            "Cache expensive report results or move them to a background job",
        ],
    },
    {
        "match": ("response time exceeded",),
        "cause": "API responses are slower than the configured latency threshold.",
        "component": "API endpoint latency",
        "fix": [
            "Profile the slow endpoint and move heavy work to background tasks",
            "Add caching for repeated requests",
            "Scale out the service or add load balancing under high load",
        ],
    },
    {
        "match": ("redis", "cache"),
        "cause": "The Redis cache is unavailable, so every request hits the database.",
        "component": "Cache (Redis)",
        "fix": [
            "Check that the Redis server is running and reachable",
            "Verify REDIS_URL and network/firewall rules",
            "Add a circuit breaker so cache failures degrade gracefully",
        ],
    },
    {
        "match": ("connection refused", "timeout", "502", "gateway"),
        "cause": "A downstream dependency is failing or timing out.",
        "component": "External dependency",
        "fix": [
            "Check the health of the downstream service",
            "Add retries with exponential backoff and sensible timeouts",
            "Add a circuit breaker and a fallback response",
        ],
    },
    {
        "match": ("unhandled exception", "keyerror", "zerodivisionerror", "traceback"),
        "cause": "An unhandled exception in application code (a bug) is returning HTTP 500.",
        "component": "Application code",
        "fix": [
            "Fix the bug in the endpoint named in the log line",
            "Add input validation and defensive checks",
            "Add a unit test that reproduces the failing case",
        ],
    },
    {
        "match": ("high cpu",),
        "cause": "CPU usage is above the warning threshold.",
        "component": "Host resources",
        "fix": [
            "Identify CPU-heavy endpoints with a profiler",
            "Scale horizontally or allocate more CPU",
        ],
    },
    {
        "match": ("simulated error", "error fetching", "error inserting"),
        "cause": "Requests are failing with server errors (HTTP 500).",
        "component": "Application endpoint",
        "fix": [
            "Inspect the failing endpoint's error handling",
            "Add retries for transient failures",
            "Alert when the error rate stays above 5%",
        ],
    },
]


def _parse(lines):
    parsed = []
    for line in lines:
        m = LOG_RE.match(line.strip())
        if m:
            parsed.append({"Timestamp": m["ts"], "Log Level": m["level"], "Message": m["msg"]})
        else:
            parsed.append({"Timestamp": None, "Log Level": "UNKNOWN", "Message": line.strip()})
    return parsed


def analyse(service: str, lines: list, metrics: dict) -> dict:
    parsed = _parse(lines)
    text = " ".join(lines).lower()

    matched = [r for r in RULES if any(k in text for k in r["match"])] or [RULES[-1]]
    primary = matched[0]

    errors = sum(1 for p in parsed if p["Log Level"] in ("ERROR", "CRITICAL"))
    error_rate = metrics.get("error_rate") or 0
    if errors >= 5 or error_rate >= 20:
        severity = "High"
    elif errors >= 1 or error_rate >= 5:
        severity = "Medium"
    else:
        severity = "Low"

    comparison = {}
    if metrics.get("response_time") is not None and metrics["response_time"] > 2:
        comparison["Response Time"] = f"{metrics['response_time']:.2f}s, above the 2s threshold"
    if metrics.get("db_query_time") is not None and metrics["db_query_time"] > 1.5:
        comparison["DB Query Time"] = f"{metrics['db_query_time']:.2f}s, above the 1.5s threshold"
    if error_rate > 5:
        comparison["Error Rate"] = f"{error_rate:.1f}% of requests failing (target < 5%)"
    if metrics.get("cpu_usage") is not None and metrics["cpu_usage"] > 85:
        comparison["CPU Usage"] = f"{metrics['cpu_usage']:.1f}%, above 85%"
    if not comparison:
        comparison["Overall"] = "Metrics within normal range; anomaly is visible in logs only"

    fixes = []
    for rule in matched[:3]:
        for f in rule["fix"]:
            if f not in fixes:
                fixes.append(f)

    return {
        "Root Cause": " ".join(r["cause"] for r in matched[:2]),
        "Severity Level": severity,
        "Affected Services": [service] + [r["component"] for r in matched[:2]],
        "Metrics Analysis": {
            "CPU Usage": metrics.get("cpu_usage"),
            "Memory Usage": metrics.get("memory_usage"),
            "Response Time": metrics.get("response_time"),
            "Error Rate": metrics.get("error_rate"),
            "DB Query Time": metrics.get("db_query_time"),
            "Throughput": metrics.get("throughput"),
        },
        "Log Analysis": parsed[-10:],
        "Performance Comparison": comparison,
        "Recommended Solution": fixes[:5],
        "Next Steps": [
            f"Review recent {service} logs in Grafana (Loki) around the reported timestamps",
            "Watch the error rate and response time panels after applying the fix",
            "Add an alert rule for this condition",
        ],
    }
