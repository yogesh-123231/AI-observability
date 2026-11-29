"""Traffic generator: sends a realistic mix of requests to the services so the
dashboards are alive and errors/warnings appear regularly for the AI agent.

Configure with env vars:
  TRAFFIC_TARGETS   comma separated base URLs   (default http://localhost:8000,http://localhost:8001)
  TRAFFIC_INTERVAL  seconds between requests     (default 1.0)
  TRAFFIC_ENABLED   set to "false" to disable    (default true)
"""

import json
import os
import random
import time
import urllib.error
import urllib.request

TARGETS = [t.strip().rstrip("/") for t in (os.getenv("TRAFFIC_TARGETS") or "http://localhost:8000,http://localhost:8001").split(",") if t.strip()]
INTERVAL = float(os.getenv("TRAFFIC_INTERVAL", "1.0"))
ENABLED = (os.getenv("TRAFFIC_ENABLED", "true").lower() not in ("0", "false", "no"))

# (method, path, weight)
ENDPOINTS = [
    ("GET", "/get_data", 35),
    ("POST", "/add_data", 20),
    ("GET", "/", 20),
    ("GET", "/error", 9),
    ("GET", "/slow", 7),
    ("GET", "/slow_query", 6),
    ("GET", "/crash", 3),
]
NAMES = ["alpha", "beta", "gamma", "delta", "omega", "sigma"]


def send(base: str, method: str, path: str):
    body, headers = None, {}
    if method == "POST":
        body = json.dumps({"name": random.choice(NAMES), "value": random.randint(1, 1000)}).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception as exc:
        return f"unreachable ({type(exc).__name__})"


def main():
    if not ENABLED:
        print("Traffic generator disabled (TRAFFIC_ENABLED=false). Sleeping.")
        while True:
            time.sleep(3600)
    print(f"Traffic generator -> {TARGETS} every {INTERVAL}s")
    weights = [w for _, _, w in ENDPOINTS]
    count = 0
    while True:
        method, path, _ = random.choices(ENDPOINTS, weights=weights)[0]
        base = random.choice(TARGETS)
        status = send(base, method, path)
        count += 1
        if count % 30 == 0 or status != 200:
            print(f"[{count}] {method} {base}{path} -> {status}", flush=True)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
