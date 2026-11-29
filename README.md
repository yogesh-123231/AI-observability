<div align="center">

# 🔭 AI-Powered Observability & Log Analysis System

**Real-time monitoring + LLM-powered root cause analysis for distributed services**

<p>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white" alt="LangChain">
  <img src="https://img.shields.io/badge/Groq_LLM-F55036?style=for-the-badge&logoColor=white" alt="Groq">
  <img src="https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>
<p>
  <img src="https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white" alt="Prometheus">
  <img src="https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white" alt="Grafana">
  <img src="https://img.shields.io/badge/Loki-F2CC0C?style=for-the-badge&logo=grafana&logoColor=black" alt="Loki">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis">
</p>

[✨ Features](#-key-features) •
[🏗️ Architecture](#️-system-architecture) •
[🚀 Quick Start](#-quick-start) •
[🎬 Demo](#-demo-walkthrough) •
[🧰 Commands](#-command-reference) •
[⚙️ Configuration](#️-configuration) •
[🛠️ Troubleshooting](#️-troubleshooting)

</div>

---

## 📖 Table of Contents

1. [📌 Introduction](#-introduction)
2. [✨ Key Features](#-key-features)
3. [🏗️ System Architecture](#️-system-architecture)
4. [🔄 How It Works (Step by Step)](#-how-it-works-step-by-step)
5. [🧩 Components in Detail](#-components-in-detail)
6. [🧪 Technologies Used](#-technologies-used)
7. [📂 Project Structure](#-project-structure)
8. [✅ Prerequisites](#-prerequisites)
9. [🚀 Quick Start](#-quick-start)
10. [🌐 Access the Services](#-access-the-services)
11. [🎬 Demo Walkthrough](#-demo-walkthrough)
12. [🧰 Command Reference](#-command-reference)
13. [⚙️ Configuration](#️-configuration)
14. [📤 AI Output Structure](#-ai-output-structure)
15. [🔌 API Reference](#-api-reference)
16. [📊 Grafana Dashboard Panels](#-grafana-dashboard-panels)
17. [🛡️ Reliability & Quota Protection](#️-reliability--quota-protection)
18. [🛠️ Troubleshooting](#️-troubleshooting)
19. [💻 Running Without Docker](#-running-without-docker-optional)
20. [⚠️ Known Limitations](#️-known-limitations)
21. [🔮 Future Scope](#-future-scope)
22. [🙏 Credits](#-credits)

---

## 📌 Introduction

Modern distributed systems produce **huge volumes of logs and metrics**. When something breaks,
engineers must dig through dashboards and log files by hand to find out *what* went wrong and *why*,
which slows down incident response.

This project combines a standard **observability stack** (Prometheus, Loki, Grafana) with an
**AI agent** powered by a Large Language Model (LLM). The agent:

- 👀 **watches** the logs of every service in real time,
- 🚨 **detects** anomalies (`ERROR` and `WARNING` events),
- 🧠 **analyses** them together with live metrics and the source code of the failing endpoint,
- 📝 **produces** a structured root cause analysis with severity, affected services and recommended fixes,
- 📡 **publishes** the result to Grafana, a live web page, a WebSocket stream and a REST API.

This shortens **MTTD** (Mean Time To Detect) and **MTTR** (Mean Time To Resolve) for production issues.

> 💡 The entire system (10 services) starts with **one command**: `docker compose up -d --build`

---

## ✨ Key Features

| | Feature | Description |
|---|---|---|
| 📈 | **Real-time metrics** | CPU, memory, response time, error rate, throughput and DB query time, scraped by Prometheus every 5s |
| 📜 | **Centralised logging** | Logs from all services shipped by Promtail into Loki |
| 📊 | **Pre-built Grafana dashboard** | Loaded automatically on startup, with no manual setup |
| 🚨 | **Anomaly detection** | Triggers on `ERROR` / `WARNING` log levels (configurable) |
| 🧠 | **LLM root cause analysis** | LangChain + Groq (`openai/gpt-oss-120b`) returns structured JSON reports |
| 🔍 | **Code-aware analysis** | The agent sends the source code of the endpoint named in the error log, so the AI can point to the exact bug |
| 📦 | **Smart batching** | Anomalies are grouped per service with a cooldown, so you get one analysis per incident window |
| 🛡️ | **Quota protection** | Cooldown plus an hourly cap keep usage within Groq's free tier |
| 🔁 | **Automatic fallback** | Built-in rule-based analyser takes over if the LLM is unavailable (no key, rate limit, offline) |
| 📡 | **Live streaming** | WebSocket feed, a live web page and a terminal client |
| 🖥️ | **Distributed services** | Two independent monitored services (one with a Redis cache, one without) |
| 🎮 | **Demo traffic generator** | Realistic traffic including failures, slow requests, slow DB queries and code bugs |
| 🐳 | **One-command deployment** | Everything containerised with Docker Compose |

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    T["🎮 Traffic Generator"] --> S1
    T --> S2

    subgraph Services["🖥️ Monitored Services"]
        S1["Slave1 :8000<br/>FastAPI"]
        S2["Slave2 :8001<br/>FastAPI + Redis cache"]
    end

    S1 --> PG[("🐘 PostgreSQL :5432")]
    S2 --> PG
    S2 --> RD[("🟥 Redis :6379")]

    S1 -- "writes slave1.log" --> LOGS[["📁 logs/"]]
    S2 -- "writes slave2.log" --> LOGS

    LOGS -- "tails logs" --> AG["🧠 AI Agent :8002<br/>LangChain + Groq"]
    AG -- "writes ai_analysis.log" --> LOGS
    AG <-- "LLM request / JSON report" --> GQ["☁️ Groq Cloud LLM"]

    LOGS --> PT["🚚 Promtail"] --> LK["📜 Loki :3100"]
    S1 -- "/metrics" --> PR["📈 Prometheus :9090"]
    S2 -- "/metrics" --> PR
    AG -- "/metrics" --> PR

    PR --> GF["📊 Grafana :3000"]
    LK --> GF

    AG -- "WebSocket /ws" --> UI["🌐 Live Web Page"]
    AG -- "WebSocket /ws" --> CLI["💻 agentrun.py"]
```

### 🧱 Layers

| Layer | Components | Responsibility |
|---|---|---|
| **Application layer** | `slave1`, `slave2`, `traffic` | Serve requests, generate logs and metrics |
| **Data layer** | `postgres`, `redis` | Database and cache used by the services |
| **Collection layer** | `prometheus`, `promtail` | Pull metrics and ship logs |
| **Storage layer** | Prometheus TSDB, `loki` | Store time-series metrics and logs |
| **Intelligence layer** | `agent` + Groq LLM | Detect anomalies and generate root cause analysis |
| **Visualisation layer** | `grafana`, agent web page, `agentrun.py` | Show metrics, logs and AI insights |

---

## 🔄 How It Works (Step by Step)

```mermaid
sequenceDiagram
    participant U as 👤 User / Traffic
    participant S as 🖥️ Slave Service
    participant L as 📁 Log File
    participant A as 🧠 AI Agent
    participant G as ☁️ Groq LLM
    participant V as 📊 Grafana / Web Page

    U->>S: HTTP request (e.g. GET /crash)
    S->>S: Exception occurs
    S->>L: ERROR - Unhandled exception on GET /crash: KeyError
    A->>L: Polls file every 1s, reads new lines
    A->>A: Detects ERROR, collects metrics, batches anomalies
    A->>A: Extracts source code of the /crash endpoint
    A->>G: Prompt = logs + metrics + code
    G-->>A: Structured JSON root cause report
    A->>L: Appends to ai_analysis.log
    A-->>V: Broadcasts over WebSocket
    L-->>V: Promtail → Loki → Grafana "AI insights" panel
```

1. **A request hits a service.** It might come from the traffic generator, a browser, or the demo buttons.
2. **The service logs everything.** Each request writes a `Metrics updated` line (CPU, memory, latency, error rate, throughput, DB time). Failures write `ERROR` lines and slow operations write `WARNING` lines.
3. **Prometheus scrapes `/metrics`** on every service every 5 seconds.
4. **Promtail tails the log files** and pushes them to Loki, labelled by `service` and `level`.
5. **The AI agent tails the same log files.** It keeps the latest metrics for each service and collects `ERROR`/`WARNING` lines.
6. **Batching and cooldown.** The first anomaly is analysed immediately. Further anomalies for the same service are grouped until the cooldown (default 120s) ends.
7. **Prompt building.** The agent combines the anomalous log lines, the latest metrics, and the source code of the endpoint mentioned in the logs.
8. **LLM inference.** LangChain sends the prompt to Groq in JSON mode, and the model returns a structured report.
9. **Fallback.** If the LLM fails (bad key, rate limit, no internet), the rule-based analyser builds a report in the same format.
10. **Publishing.** The report is written to `logs/ai_analysis.log` (which goes to Loki and then Grafana), broadcast over the WebSocket, kept in memory for the REST API, and counted in Prometheus metrics.

---

## 🧩 Components in Detail

<details>
<summary><b>🖥️ Slave1 (port 8000): service without a cache</b></summary>

- FastAPI application that opens a **new PostgreSQL connection per request**.
- Writes logs to `logs/slave1.log`.
- Exposes custom Prometheus gauges: `cpu_usage_slave1`, `memory_usage_slave1`, `response_time_slave1`,
  `error_rate_slave1`, `throughput_slave1`, `db_query_time_slave1`.
- Also exposes standard HTTP metrics (`http_requests_total`, `http_request_duration_seconds`) through the
  Prometheus FastAPI Instrumentator.
- Includes deliberate demo failures (see the [endpoint table](#-api-reference)).

</details>

<details>
<summary><b>🖥️ Slave2 (port 8001): service with a connection pool and Redis cache</b></summary>

- Uses an **asyncpg connection pool** and caches `/get_data` results in **Redis** for 60 seconds.
- The cache is cleared automatically when new data is added through `/add_data`.
- If Redis goes down, it logs a `WARNING` and **keeps serving from the database** (graceful degradation).
- Writes logs to `logs/slave2.log`, with metrics named `*_slave2`.

</details>

<details>
<summary><b>🧠 AI Agent (port 8002): the "LLM server"</b></summary>

- Polls `slave1.log` and `slave2.log` every second, from the moment it starts.
- Parses metrics from log lines and detects anomalies at the configured levels.
- Builds code-aware prompts using Python's `ast` module to pull out the exact endpoint function.
- Calls the Groq LLM through LangChain in a background thread, so the agent never freezes.
- Provides a **WebSocket** (`/ws`), a **REST API** (`/analyses`, `/analyze`, `/health`), a **live web page** (`/`)
  and its own **Prometheus metrics** (`/metrics`).

</details>

<details>
<summary><b>🔁 Rule-based fallback analyser</b></summary>

- Keyword rules cover slow DB queries, latency, Redis or cache failures, downstream timeouts,
  code exceptions, high CPU, and generic server errors.
- Severity is based on the number of errors and the current error rate.
- Produces **exactly the same JSON structure** as the LLM, so every consumer keeps working.

</details>

<details>
<summary><b>🎮 Traffic generator</b></summary>

Sends one request per second (configurable) to a random service with this weighted mix:

| Endpoint | Weight | Purpose |
|---|---|---|
| `GET /get_data` | 35% | Normal DB reads |
| `POST /add_data` | 20% | Normal DB writes |
| `GET /` | 20% | Normal traffic |
| `GET /error` | 9% | Random failures → `ERROR` |
| `GET /slow` | 7% | High latency → `WARNING` |
| `GET /slow_query` | 6% | Slow SQL → `WARNING` |
| `GET /crash` | 3% | Code bug → `ERROR` |

</details>

<details>
<summary><b>📈 Prometheus · 📜 Loki · 🚚 Promtail · 📊 Grafana</b></summary>

- **Prometheus** scrapes `slave1:8000`, `slave2:8001`, `agent:8002` and itself every 5s, and keeps 7 days of data.
- **Promtail** reads `logs/*.log`, extracts the `level` label from each line, and labels AI analyses by `service` and `severity`.
- **Loki** stores logs for 7 days (TSDB schema v13, single-binary mode).
- **Grafana** gets both data sources and the dashboard automatically at startup (provisioning), and the dashboard is set as the home page.

</details>

---

## 🧪 Technologies Used

| Technology | Version | Purpose |
|---|---|---|
| 🐍 Python | 3.12 | Services, agent and traffic generator |
| ⚡ FastAPI + Uvicorn | 0.165 / 0.54 | REST APIs and WebSocket server |
| 🦜 LangChain | langchain-core 1.8, langchain-groq 1.2 | Prompt templating and LLM chain |
| ☁️ Groq Cloud | `openai/gpt-oss-120b` | LLM inference |
| 📈 Prometheus | v2.55.1 | Metrics collection and storage |
| 📜 Loki | 3.2.1 | Log aggregation |
| 🚚 Promtail | 3.2.1 | Log shipping |
| 📊 Grafana | 11.3.0 | Dashboards and visualisation |
| 🐘 PostgreSQL | 16 | Application database |
| 🟥 Redis | 7 | Cache for slave2 |
| 🐳 Docker Compose | v2 | Orchestration of all 10 services |
| 🔌 WebSockets | 17.4 | Real-time streaming of analyses |

---

## 📂 Project Structure

```
ai-observability/
├── 🐳 docker-compose.yml          # Defines and wires all 10 services
├── 🔐 .env                        # Your secrets + settings (NOT committed to git)
├── 📄 .env.example                # Template of .env (safe to commit)
├── 🙈 .gitignore                  # Keeps .env, logs and caches out of git
├── 💻 agentrun.py                 # Terminal client that prints AI analyses live
├── 📦 requirements.txt            # Python dependencies (for running without Docker)
├── 📘 README.md                   # This file
│
├── 📁 app/                        # All Python application code
│   ├── 🐳 Dockerfile              # Image used by slave1, slave2, agent and traffic
│   ├── 📦 requirements.txt        # Pinned Python dependencies
│   ├── 🖥️ slave1.py               # Monitored service #1 (no cache)
│   ├── 🖥️ slave2.py               # Monitored service #2 (pool + Redis cache)
│   ├── 🧰 common.py               # Shared logging, metrics and middleware
│   ├── 🧠 agent.py                # AI agent: log tailing, batching, WebSocket, REST, metrics
│   ├── 🦜 pipeline.py             # LangChain prompt + Groq model configuration
│   ├── 🔁 fallback.py             # Rule-based analyser (used when the LLM is unavailable)
│   ├── 🎮 traffic.py              # Demo traffic generator
│   ├── 🧾 model.py                # Pydantic models + JSON encoder
│   └── 🌐 static/index.html       # Live AI analysis web page
│
├── 📁 db/
│   └── 🗄️ init.sql                # Creates the sample_data table + seed rows
│
├── 📁 logs/                       # Log files appear here at runtime
│   ├── slave1.log  slave2.log     #   service logs
│   ├── agent.log                  #   agent's own logs
│   └── ai_analysis.log            #   one JSON analysis per line
│
└── 📁 monitoring/
    ├── prometheus/prometheus.yml           # Scrape targets
    ├── loki/loki-config.yaml               # Loki storage + retention
    ├── promtail/promtail.yml               # Which log files to ship + labels
    └── grafana/
        ├── provisioning/datasources/       # Prometheus + Loki data sources
        ├── provisioning/dashboards/        # Dashboard loader config
        └── dashboards/observability.json   # The dashboard itself
```

---

## ✅ Prerequisites

| Requirement | Why | Get it |
|---|---|---|
| 🐳 **Docker Desktop** (Windows/macOS) or Docker Engine + Compose (Linux) | Runs all services | [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/) |
| 🔑 **Groq API key** (free) | Powers the AI analysis | [console.groq.com/keys](https://console.groq.com/keys) |
| 💾 ~3 GB free disk, 4 GB RAM for Docker | Images + containers | – |
| 🧑‍💻 VS Code (optional) | Editing `.env` and viewing logs | [code.visualstudio.com](https://code.visualstudio.com/) |
| 🐍 Python 3.10+ (optional) | Only for `agentrun.py` or running without Docker | [python.org](https://www.python.org/downloads/) |

> 🪟 **Windows:** during the Docker Desktop install, keep **"Use WSL 2"** ticked. If Docker says WSL needs
> updating, run `wsl --update` in PowerShell as Administrator.

---

## 🚀 Quick Start

### 1️⃣ Get the project
```bash
git clone https://github.com/<your-username>/ai-observability.git
cd ai-observability
```
*(Or extract the zip and open the folder that contains `docker-compose.yml`.)*

### 2️⃣ Create your `.env`
If `.env` doesn't exist (for example after cloning from GitHub), create it from the template:
```bash
# Windows (PowerShell)
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

### 3️⃣ Add your Groq key
Open `.env` and replace the placeholder:
```env
GROQ_API_KEY=gsk_your_real_key_here
```
💾 Save the file.

### 4️⃣ Start Docker Desktop
Wait until it shows **"Engine running"** 🟢.

### 5️⃣ Build and start everything
```bash
docker compose up -d --build
```
⏳ The first run downloads about 1.5 GB of images and takes 3–10 minutes. Later starts take seconds.

### 6️⃣ Verify
```bash
docker compose ps            # all 10 services should be "Up"
docker compose logs agent    # should show: LLM: Groq openai/gpt-oss-120b
```

### 7️⃣ Open the dashboards
- 📊 Grafana → http://localhost:3000
- 🧠 AI agent page → http://localhost:8002

🎉 **Done!** The first AI analyses appear within about a minute.

---

## 🌐 Access the Services

| Service | URL | Credentials | What you'll see |
|---|---|---|---|
| 📊 **Grafana** | http://localhost:3000 | `admin` / `admin` (or anonymous view) | Full observability dashboard |
| 🧠 **AI Agent page** | http://localhost:8002 | – | Live AI analyses + demo buttons |
| 📈 **Prometheus** | http://localhost:9090 | – | Raw metrics, `/targets` health |
| 🖥️ **Slave1 API docs** | http://localhost:8000/docs | – | Swagger UI ("Try it out") |
| 🖥️ **Slave2 API docs** | http://localhost:8001/docs | – | Swagger UI |
| 🔌 **Agent API docs** | http://localhost:8002/docs | – | Swagger UI for the agent |
| 📜 **Loki** | http://localhost:3100/ready | – | Health check only (query logs through Grafana) |
| 🐘 **PostgreSQL** | `localhost:5432` | `observability` / `observability` | Connect with pgAdmin / DBeaver |
| 🟥 **Redis** | `localhost:6379` | – | Connect with RedisInsight |

---

## 🎬 Demo Walkthrough

> 🎯 Tip for live presentations: set `ANALYSIS_COOLDOWN_SECONDS=30` in `.env`, then run `docker compose up -d`.

| Step | Action | What happens |
|---|---|---|
| 1 | Open **Grafana** and the **agent page** side by side | Live graphs and an AI feed |
| 2 | Click **"slave1 · /crash (code bug)"** on the agent page | `ERROR` appears in Grafana's *Errors & warnings* panel |
| 3 | Wait a few seconds | An AI card shows the exact bug (`KeyError 'max_retries'`) with fixes |
| 4 | Click **"slave2 · /slow_query (slow DB)"** 2–3 times | *DB query time* graph spikes and a `WARNING` is logged |
| 5 | Wait | The AI explains it as a database performance issue |
| 6 | Paste any log line into **"Analyse pasted logs"** | On-demand AI analysis |
| 7 | Run `python agentrun.py` in a terminal | Analyses stream live in the terminal |
| 8 | Run `docker compose stop redis` | Slave2 logs a Redis `WARNING`, keeps working, and the AI flags the cache failure |
| 9 | Run `docker compose start redis` | The cache recovers |

---

## 🧰 Command Reference

### 🐳 Docker Compose: lifecycle

| Command | What it does |
|---|---|
| `docker compose up -d --build` | 🏗️ **Builds** the Python image and **starts** all services in the background (`-d` = detached). Use this the first time and after changing code in `app/`. |
| `docker compose up -d` | ▶️ Starts everything (or applies `.env` changes) **without rebuilding**. Fast. |
| `docker compose ps` | 📋 Lists all services with their status and ports. |
| `docker compose down` | ⏹️ Stops and removes the containers. **Data is kept** (DB, metrics, Grafana). |
| `docker compose down -v` | 🧹 Stops everything **and deletes all data volumes**, for a completely fresh start. |
| `docker compose restart agent` | 🔄 Restarts just one service (replace `agent` with any service name). |
| `docker compose stop traffic` | ⏸️ Stops the automatic demo traffic, which saves Groq quota. |
| `docker compose start traffic` | ▶️ Resumes the demo traffic. |
| `docker compose build --no-cache` | 🔨 Rebuilds the image from scratch (use this if a build behaves strangely). |

### 📜 Logs and debugging

| Command | What it does |
|---|---|
| `docker compose logs agent` | Shows the AI agent's logs (LLM status, each analysis, errors). |
| `docker compose logs -f agent` | Same, but **follows** live (`-f`). Press `Ctrl + C` to exit. |
| `docker compose logs -f slave1 slave2` | Follows both services' logs together. |
| `docker compose logs --tail 50 promtail` | Shows the last 50 lines of a service's logs. |
| `docker compose exec slave1 sh` | Opens a shell **inside** a running container. |
| `docker compose exec postgres psql -U observability` | Opens the PostgreSQL console. Try `SELECT * FROM sample_data;` |
| `docker compose exec redis redis-cli` | Opens the Redis console. Try `KEYS *` |
| `docker stats` | Live CPU and RAM usage of each container. |

### 🧪 Testing endpoints (PowerShell / terminal)

| Command | What it does |
|---|---|
| `curl http://localhost:8000/crash` | Triggers a code bug on slave1 → `ERROR` |
| `curl http://localhost:8001/slow_query` | Triggers a slow DB query on slave2 → `WARNING` |
| `curl http://localhost:8002/health` | Agent status: LLM enabled, model, calls in the last hour |
| `curl "http://localhost:8002/analyses?limit=3"` | Latest 3 AI analyses as JSON |

> 🪟 In Windows PowerShell, `curl` is an alias of `Invoke-WebRequest`. Use `curl.exe` instead to get the
> classic output, or just open the URLs in your browser.

### 💻 Terminal client

| Command | What it does |
|---|---|
| `pip install websockets` | Installs the only dependency of `agentrun.py` (one time). |
| `python agentrun.py` | Connects to `ws://localhost:8002/ws` and prints every new analysis. |
| `python agentrun.py ws://<ip>:8002/ws` | Connects to an agent running on another machine. |

---

## ⚙️ Configuration

All settings live in `.env`. After editing, run `docker compose up -d` to apply them.

| Variable | Default | Description |
|---|---|---|
| 🔑 `GROQ_API_KEY` | – | Your Groq key. If empty, only rule-based analysis is used. |
| 🧠 `GROQ_MODEL` | `openai/gpt-oss-120b` | LLM model. `openai/gpt-oss-20b` is smaller, faster and uses less quota. |
| 🐘 `DATABASE_URL` | built-in Postgres | Set this to use an external DB (e.g. Neon). Leave empty for the container. |
| 🟥 `REDIS_URL` | built-in Redis | Set this to use an external Redis (e.g. Redis Cloud). |
| ⏱️ `ANALYSIS_COOLDOWN_SECONDS` | `120` | Minimum gap between two analyses of the **same** service. |
| 🧮 `MAX_LLM_CALLS_PER_HOUR` | `20` | Hard cap on LLM calls. Above it, rule-based analysis is used. |
| 🚨 `TRIGGER_LEVELS` | `ERROR,WARNING` | Log levels that trigger analysis. |
| 🐢 `SLOW_THRESHOLD_SECONDS` | `2.0` | Responses slower than this log a `WARNING`. |
| 🗄️ `DB_SLOW_THRESHOLD_SECONDS` | `1.5` | DB queries slower than this log a `WARNING`. |
| 🔥 `CPU_WARNING_PERCENT` | `85` | CPU usage above this logs a `WARNING`. |
| 🎮 `TRAFFIC_ENABLED` | `true` | Turns the demo traffic generator on or off. |
| ⏲️ `TRAFFIC_INTERVAL` | `1.0` | Seconds between generated requests. |
| 👤 `GRAFANA_USER` / `GRAFANA_PASSWORD` | `admin` / `admin` | Grafana admin login (applies on first start only). |

> ℹ️ **Model note:** the original project used `llama-3.3-70b-versatile`, which Groq **shut down on
> 16 Aug 2026**. The default is now Groq's recommended replacement, `openai/gpt-oss-120b`. If a model is
> retired again, choose a current one from [console.groq.com/docs/models](https://console.groq.com/docs/models).

---

## 📤 AI Output Structure

Each analysis is published as a record like this (from `GET /analyses` and the WebSocket):

```json
{
  "timestamp": "2026-11-27T07:59:31+00:00",
  "service": "slave1",
  "severity": "High",
  "root_cause": "The /error endpoint intentionally fails 50% of the time ...",
  "source": "llm (openai/gpt-oss-120b)",
  "anomalies_in_batch": 6,
  "analysis": {
    "Root Cause": "The /error endpoint intentionally fails 50% of the time, inflating the error rate to ~16.7%",
    "Severity Level": "High",
    "Affected Services": ["slave1", "/error endpoint"],
    "Metrics Analysis": {
      "CPU Usage": 4.8, "Memory Usage": 9.4, "Response Time": 0.004,
      "Error Rate": 16.7, "DB Query Time": 0.005, "Throughput": 1.2
    },
    "Log Analysis": [
      {"Timestamp": "2026-11-27 07:59:20", "Log Level": "ERROR",
       "Message": "Simulated error occurred! Payment gateway returned HTTP 502 while processing order"}
    ],
    "Performance Comparison": {"Error Rate": "16.7% vs. target below 5%"},
    "Recommended Solution": ["Add retries with backoff for the payment gateway", "..."],
    "Next Steps": ["Add an alert when the error rate stays above 5%", "..."]
  }
}
```

| Field | Meaning |
|---|---|
| `source` | `llm (<model>)` means the AI produced it. `rule-based (<reason>)` means the fallback was used. |
| `anomalies_in_batch` | How many `ERROR`/`WARNING` lines were analysed together. |
| `Severity Level` | `Low`, `Medium` or `High`. |

---

## 🔌 API Reference

### 🧠 Agent (port 8002)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Live web page |
| `WS` | `/ws` | On connect sends `{"type":"history","items":[...]}`, then `{"type":"analysis", ...}` for each new analysis |
| `GET` | `/analyses?limit=10` | Latest analyses (newest first) |
| `POST` | `/analyze` | Body `{"service":"slave1","logs":"<log lines>"}` returns an immediate analysis |
| `GET` | `/health` | LLM enabled, model, watched files, LLM calls in the last hour |
| `GET` | `/metrics` | Prometheus metrics of the agent |

**Agent metrics:** `ai_anomalies_detected_total{service,level}`, `ai_analyses_total{service,severity,source}`,
`ai_last_severity{service}` (1 = Low, 2 = Medium, 3 = High), `ai_llm_latency_seconds`.

### 🖥️ Slave1 (8000) / Slave2 (8001)

| Method | Endpoint | Behaviour | Log produced |
|---|---|---|---|
| `GET` | `/` | Home | `INFO` |
| `GET` | `/health` | Health check (not logged) | – |
| `GET` | `/get_data` | Reads the latest 50 rows (slave2 uses the Redis cache) | `INFO` |
| `POST` | `/add_data` | Inserts `{"name":"x","value":1}` | `INFO` |
| `GET` | `/error` | Fails 50% of the time (HTTP 500) | `ERROR` |
| `GET` | `/slow` | Random 0.2–3.5s delay | `WARNING` if > 2s |
| `GET` | `/slow_query` | Slow SQL (`pg_sleep` 0.1–2.5s) | `WARNING` if > 1.5s |
| `GET` | `/crash` | Deliberate code bug (slave1: `KeyError`, slave2: `ZeroDivisionError`) | `ERROR` |
| `GET` | `/metrics` | Prometheus metrics | – |

---

## 📊 Grafana Dashboard Panels

| Section | Panel | Data source | Shows |
|---|---|---|---|
| 🟢 Overview | Slave1 / Slave2 / AI Agent | Prometheus | UP / DOWN status |
| 🟢 Overview | Anomalies detected (1h) | Prometheus | ERROR + WARNING count |
| 🟢 Overview | AI analyses (total) | Prometheus | Number of reports produced |
| 🟢 Overview | Last AI severity | Prometheus | Low / Medium / High per service |
| 🧠 AI | AI insights | Loki | `[severity] service — root cause`. Expand a line for the full JSON. |
| 📈 Metrics | CPU, Memory, Response time, Error rate, Throughput, DB query time | Prometheus | Both services on each graph |
| 📈 Metrics | HTTP requests by status, p95 latency | Prometheus | Standard HTTP metrics |
| 📜 Logs | ERROR / WARNING log volume | Loki | Stacked bar chart per service |
| 📜 Logs | Errors & warnings, All service logs | Loki | Searchable live log streams |

Auto-refresh: **5s** · Default range: **last 15 minutes**

---

## 🛡️ Reliability & Quota Protection

| Mechanism | How it helps |
|---|---|
| ⏱️ **Cooldown per service** | At most one LLM call per service per `ANALYSIS_COOLDOWN_SECONDS`. Anomalies in between are batched. |
| 🧮 **Hourly cap** | `MAX_LLM_CALLS_PER_HOUR` prevents draining the free daily token limit. |
| 🔁 **Automatic fallback** | Missing key, invalid key, rate limit, timeout or network error all switch to rule-based analysis. |
| 🧾 **JSON mode + safe parsing** | Requests JSON from the LLM. If a model doesn't support JSON mode, the agent retries without it automatically. |
| 🧵 **Non-blocking inference** | LLM calls run in a background thread, so log tailing never stops. |
| 🔄 **Restart policies** | Every container uses `restart: unless-stopped`. |
| 🩺 **Health-checked startup** | Services wait until Postgres and Redis report healthy. |
| 🟥 **Graceful degradation** | Slave2 keeps working (from the DB) when Redis is down. |

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---|---|
| ❌ `docker: command not found` / `cannot connect to the Docker daemon` | Start Docker Desktop and wait for "Engine running", then reopen your terminal. |
| ❌ `port is already allocated` | Another app is using that port (often a local PostgreSQL on 5432). Stop it, or change the **left** number in `docker-compose.yml`, e.g. `"5433:5432"`. |
| ⚠️ Agent page shows "LLM off" | `GROQ_API_KEY` is missing or still the placeholder. Fix `.env`, then run `docker compose up -d`. |
| ⚠️ Source shows `rule-based (LLM error: AuthenticationError)` | Wrong API key. Create a new key at console.groq.com. |
| ⚠️ Source shows `rule-based (LLM error: RateLimitError)` | Groq free limit reached. Wait, switch to `openai/gpt-oss-20b`, or stop the traffic. |
| ⚠️ `model ... does not exist` / `decommissioned` | The model was retired. Update `GROQ_MODEL` to a current model. |
| ⚠️ Source shows `rule-based (hourly LLM budget reached)` | Expected protection. Raise `MAX_LLM_CALLS_PER_HOUR` if your quota allows. |
| 📉 Grafana shows "No data" | Wait 30–60s after startup. Check http://localhost:9090/targets (all should be UP). |
| 🔁 A container keeps restarting | Run `docker compose logs <service>` to see the error. |
| 🐢 Computer is slow | In Docker Desktop, open Settings → Resources and set at least 4 GB of RAM. Or run `docker compose stop traffic`. |
| 🧹 Something is badly broken | Run `docker compose down -v`, then `docker compose up -d --build`. |

---

## 💻 Running Without Docker (Optional)

You'll need Python 3.10+ and a reachable PostgreSQL and Redis. Put their URLs in `DATABASE_URL` and `REDIS_URL`
in `.env` (free options: [Neon](https://neon.tech) and [Redis Cloud](https://redis.io/cloud/)).

```bash
python -m venv venv
venv\Scripts\activate              # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cd app
uvicorn slave1:app --port 8000     # terminal 1
uvicorn slave2:app --port 8001     # terminal 2
uvicorn agent:app  --port 8002     # terminal 3
python traffic.py                  # terminal 4 (optional)
```

Logs are written to the `logs/` folder. Prometheus, Loki and Grafana still need Docker or a manual install;
the configs in `monitoring/` work if you replace the container hostnames with `localhost`.

---

## ⚠️ Known Limitations

- 🧮 LLM inference is **batched and rate-limited** to stay within free-tier quotas. Not every single log line gets its own analysis.
- 🧑‍🔧 Analysis is **advisory**. No automatic patching or remediation is performed, and engineers make the final decision.
- 🖥️ The demo runs all services on **one Docker host**. A real deployment would run the services on separate machines.
- 📏 Custom gauges show the **latest** value of each metric. Rates and percentiles come from the standard HTTP histograms.

---

## 🔮 Future Scope

- 🔔 Alerting to Slack, email or Microsoft Teams through Grafana alert rules
- 🤖 Automated remediation (restart a service, scale out, roll back) with human approval
- 🧬 Fine-tuned or locally hosted model (e.g. via Ollama) for fully offline analysis
- 🧭 Distributed tracing with OpenTelemetry + Grafana Tempo
- ☸️ Kubernetes deployment with Helm charts
- 📚 RAG over past incidents so the AI learns from previous root causes

---

## 🙏 Credits

- Based on the original project concept by [KeerthiKeswaran](https://github.com/KeerthiKeswaran/AI-Powered-Observability-and-Log-Analysis-System), rebuilt into a complete, runnable system.
- Built with [Prometheus](https://prometheus.io), [Grafana](https://grafana.com), [Loki](https://grafana.com/oss/loki/), [LangChain](https://www.langchain.com) and [Groq](https://groq.com).

<div align="center">

⭐ **If you find this project useful, consider giving it a star!** ⭐

</div>