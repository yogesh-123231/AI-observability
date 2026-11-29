"""Slave2 - monitored service with a Postgres connection pool and a Redis cache.

Same endpoints as slave1. Additional behaviour:
  - /get_data is served from Redis when cached (cache invalidated on /add_data)
  - if Redis is down it logs a WARNING and falls back to Postgres
"""

import asyncio
import json
import random
import time
from contextlib import asynccontextmanager

import asyncpg
import redis.asyncio as redis
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from common import (
    DATABASE_URL,
    DB_SLOW_THRESHOLD,
    REDIS_URL,
    ServiceMetrics,
    install_metrics_middleware,
    setup_logger,
    wait_for_database,
)
from model import DateTimeEncoder, SampleData

SERVICE = "slave2"
CACHE_KEY = "sample_data"
logger = setup_logger(SERVICE)
metrics = ServiceMetrics(SERVICE)

state = {"pool": None, "redis": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Slave2 server starting...")
    await wait_for_database(logger)
    try:
        state["pool"] = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
    except Exception as exc:
        logger.error(f"Could not create database pool: {exc}")
    try:
        state["redis"] = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=2)
        await state["redis"].ping()
        logger.info("Redis connection OK.")
    except Exception as exc:
        logger.warning(f"Redis unavailable at startup, caching disabled until it recovers: {exc}")
    yield
    if state["pool"]:
        await state["pool"].close()
    if state["redis"]:
        await state["redis"].aclose()
    logger.info("Slave2 server shutting down.")


app = FastAPI(title="Slave2 Service", lifespan=lifespan)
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


def _pool():
    if state["pool"] is None:
        raise RuntimeError("database pool is not available")
    return state["pool"]


def _check_db_time(db_time: float):
    metrics.set_db_time(db_time)
    logger.info(f"DB Query Time: {db_time:.3f}s")
    if db_time > DB_SLOW_THRESHOLD:
        logger.warning(f"Database query took too long ({db_time:.2f}s, threshold {DB_SLOW_THRESHOLD}s)")


async def _cache_get():
    if state["redis"] is None:
        return None
    try:
        return await state["redis"].get(CACHE_KEY)
    except Exception as exc:
        logger.warning(f"Redis unavailable, serving from database: {exc}")
        return None


async def _cache_set(value: str):
    if state["redis"] is None:
        return
    try:
        await state["redis"].set(CACHE_KEY, value, ex=60)
    except Exception as exc:
        logger.warning(f"Could not write to Redis cache: {exc}")


async def _cache_invalidate():
    if state["redis"] is None:
        return
    try:
        await state["redis"].delete(CACHE_KEY)
    except Exception as exc:
        logger.warning(f"Could not invalidate Redis cache: {exc}")


@app.get("/")
def home():
    logger.info("Home endpoint accessed")
    return {"message": "Slave2 Server Running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/get_data")
async def get_data():
    try:
        logger.info("Fetching data...")
        cached = await _cache_get()
        if cached:
            logger.info("Cache hit: returning cached data.")
            return {"data": json.loads(cached), "cached": True}

        start = time.perf_counter()
        async with _pool().acquire() as conn:
            rows = await conn.fetch("SELECT id, name, value, created_at FROM sample_data ORDER BY id DESC LIMIT 50")
        _check_db_time(time.perf_counter() - start)
        data = [dict(row) for row in rows]
        await _cache_set(json.dumps(data, cls=DateTimeEncoder))
        logger.info(f"Cache miss: data fetched from database ({len(data)} rows).")
        return {"data": data, "cached": False}
    except Exception as exc:
        logger.error(f"Error fetching data: {exc}")
        raise HTTPException(status_code=500, detail=f"Error fetching data: {exc}")


@app.post("/add_data")
async def add_data(data: SampleData):
    try:
        logger.info("Inserting new data into the database...")
        start = time.perf_counter()
        async with _pool().acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO sample_data (name, value) VALUES ($1, $2) RETURNING id, created_at",
                data.name,
                data.value,
            )
        _check_db_time(time.perf_counter() - start)
        await _cache_invalidate()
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
    logger.error("Simulated error occurred! Inventory service connection refused (timeout after 5s)")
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
        async with _pool().acquire() as conn:
            await conn.execute("SELECT pg_sleep($1)", seconds)
        _check_db_time(time.perf_counter() - start)
        return {"message": "Report generated"}
    except Exception as exc:
        logger.error(f"Error running report query: {exc}")
        raise HTTPException(status_code=500, detail=f"Error running report query: {exc}")


@app.get("/crash")
def crash():
    # Deliberate bug: division by zero when there are no items -> unhandled exception
    items = []
    return {"average": sum(items) / len(items)}
