"""FoodGuard API composition root: app factory, middleware, lifespan."""

import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from logging_config import configure_logging
from repositories import initialize_lakebase, verify_gold_tables
from routers import ai_jobs, analytics, auth, cases, dashboard, establishments, visits
from starlette.middleware.base import RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

configure_logging()
logger = logging.getLogger(__name__)

API_KEY = os.getenv("FOODGUARD_API_KEY", "foodguard-demo")

AUTH_EXEMPT_PATHS = {"/api/auth/login"}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting FoodGuard API")
    initialize_lakebase()
    verify_gold_tables()
    logger.info("FoodGuard API startup checks completed")
    yield
    logger.info("Stopping FoodGuard API")


app = FastAPI(title="FoodGuard API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_methods=["GET", "POST", "PATCH", "PUT", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(establishments.router)
app.include_router(cases.router)
app.include_router(visits.router)
app.include_router(ai_jobs.router)
app.include_router(analytics.router)


@app.middleware("http")
async def require_api_key(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    path = request.url.path
    if (
        path.startswith("/api")
        and path not in AUTH_EXEMPT_PATHS
        and request.method != "OPTIONS"
        and request.headers.get("X-API-Key") != API_KEY
    ):
        return JSONResponse(
            status_code=401,
            content={"detail": "Missing or invalid X-API-Key header."},
        )
    return await call_next(request)


@app.middleware("http")
async def log_requests(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    started_at = time.perf_counter()
    logger.debug(
        "Request started method=%s path=%s",
        request.method,
        request.url.path,
    )
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Request failed method=%s path=%s",
            request.method,
            request.url.path,
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    log = logger.error if response.status_code >= 500 else logger.info
    log(
        "Request completed method=%s path=%s status=%s duration_ms=%.1f",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
