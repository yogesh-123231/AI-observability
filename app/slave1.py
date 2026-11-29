"""Slave1 - monitored service that opens a new DB connection per request (no cache).

Endpoints used for the demo:
  GET  /             home
  GET  /health       health check (not logged)
  GET  /get_data     read rows from Postgres
  POST /add_data     insert a row  {"name": "x", "value": 1}
  GET  /error        fails 50% of the time  -> ERROR log
  GET  /slow         random 0.2-3.5s delay  -> WARNING when > SLOW_THRESHOLD_SECONDS
  GET  /slow_query   slow SQL (pg_sleep)    -> WARNING when > DB_SLOW_THRESHOLD_SECONDS
  GET  /crash        unhandled exception    -> ERROR log
  GET  /metrics      Prometheus metrics
"""

import asyncio
import random
import time
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from common import (
    DATABASE_URL,
    DB_SLOW_THRESHOLD,
    ServiceMetrics,
    install_metrics_middleware,
    setup_logger,
    wait_for_database,
)
from model import SampleData

SERVICE = "slave1"
logger = setup_logger(SERVICE)
metrics = ServiceMetrics(SERVICE)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Slave1 server starting...")
    await wait_for_database(logger)
    yield
    logger.info("Slave1 server shutting down.")


app = FastAPI(title="Slave1 Service", lifespan=lifespan)
# metrics middleware first, CORS last (outermost) so even 500 responses carry CORS headers
install_metrics_middleware(app, logger, metrics)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
Instrumentator(excluded_handlers=["/metrics", "/health"]).instrument(app).expose(app, include_in_schema=False)


def _check_db_time(db_time: float):
    metrics.set_db_time(db_time)
    logger.info(f"DB Query Time: {db_time:.3f}s")
    if db_time > DB_SLOW_THRESHOLD:
        logger.warning(f"Database query took too long ({db_time:.2f}s, threshold {DB_SLOW_THRESHOLD}s)")


@app.get("/")
def home():
    logger.info("Home endpoint accessed")
    return {"message": "Slave1 Server Running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/get_data")
async def get_data():
    try:
        logger.info("Fetching data from the database...")
        start = time.perf_counter()
        conn = await asyncpg.connect(DATABASE_URL, timeout=5)
        try:
            rows = await conn.fetch("SELECT id, name, value, created_at FROM sample_data ORDER BY id DESC LIMIT 50")
        finally:
            await conn.close()
        _check_db_time(time.perf_counter() - start)
        logger.info(f"Data fetched successfully ({len(rows)} rows).")
        return {"data": [dict(row) for row in rows]}
    except Exception as exc:
        logger.error(f"Error fetching data: {exc}")
        raise HTTPException(status_code=500, detail=f"Error fetching data: {exc}")


@app.post("/add_data")
async def add_data(data: SampleData):
    try:
        logger.info("Inserting new data into the database...")
        start = time.perf_counter()
        conn = await asyncpg.connect(DATABASE_URL, timeout=5)
        try:
            row = await conn.fetchrow(
                "INSERT INTO sample_data (name, value) VALUES ($1, $2) RETURNING id, created_at",
                data.name,
                data.value,
            )
        finally:
            await conn.close()
        _check_db_time(time.perf_counter() - start)
        logger.info("Data inserted successfully.")
        return {"id": row["id"], "name": data.name, "value": data.value, "created_at": row["created_at"]}
    except Exception as exc:
        logger.error(f"Error inserting data: {exc}")
        raise HTTPException(status_code=500, detail=f"Error inserting data: {exc}")


@app.get("/error")
def error_endpoint():
    if random.choice([True, False]):
        logger.info("/error endpoint accessed successfully")
        return {"message": "Success"}
    logger.error("Simulated error occurred! Payment gateway returned HTTP 502 while processing order")
    raise HTTPException(status_code=500, detail="Simulated Server Error")


@app.get("/slow")
async def slow_endpoint():
    delay = random.uniform(0.2, 3.5)
    logger.info(f"Processing slow request (simulated work {delay:.2f}s)")
    await asyncio.sleep(delay)
    return {"message": "Slow response", "delay_seconds": round(delay, 2)}


@app.get("/slow_query")
async def slow_query():
    seconds = random.uniform(0.1, 2.5)
    try:
        logger.info("Running heavy report query...")
        start = time.perf_counter()
        conn = await asyncpg.connect(DATABASE_URL, timeout=5)
        try:
            await conn.execute("SELECT pg_sleep($1)", seconds)
        finally:
            await conn.close()
        _check_db_time(time.perf_counter() - start)
        return {"message": "Report generated"}
    except Exception as exc:
        logger.error(f"Error running report query: {exc}")
        raise HTTPException(status_code=500, detail=f"Error running report query: {exc}")


@app.get("/crash")
def crash():
    # Deliberate bug: KeyError from a missing config key -> unhandled exception
    config = {"timeout": 30}
    return {"retries": config["max_retries"]}
