import signal
import uuid
import time
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from src.config import settings
from src.database import init_db, close_db
from src.exceptions import AppException, app_exception_handler
from src.documents.router import router as documents_router
from src.auth.router import router as auth_router
from src.logging_config import setup_logging, request_id_var
from src.monitoring.metrics import (
    HTTP_REQUEST_DURATION, HTTP_REQUESTS_TOTAL, HTTP_REQUESTS_IN_PROGRESS,
)
from src.security import SecurityHeadersMiddleware

setup_logging()
logger = structlog.get_logger()

metrics_app = make_asgi_app()

_redis_client = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _redis_client
    await init_db()

    import redis.asyncio as aioredis
    _redis_client = aioredis.from_url(settings.REDIS_URL)

    from minio import Minio
    client = Minio(settings.MINIO_ENDPOINT, access_key=settings.MINIO_ACCESS_KEY, secret_key=settings.MINIO_SECRET_KEY, secure=settings.MINIO_SECURE)
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)
    logger.info("app_started", bucket=settings.MINIO_BUCKET)

    yield

    logger.info("app_shutting_down")
    if _redis_client:
        await _redis_client.aclose()
    await close_db()
    logger.info("app_stopped")


def create_app() -> FastAPI:
    application = FastAPI(
        title="AI Document Processing Pipeline",
        description="B2B/B2C backend service for asynchronous document processing",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.add_exception_handler(AppException, app_exception_handler)

    @application.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request_id_var.set(req_id)

        method = request.method
        path = request.url.path
        client_ip = request.client.host if request.client else "unknown"

        HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=path).inc()

        start = time.time()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration = time.time() - start
            status_code = 500
            HTTP_REQUEST_DURATION.labels(method=method, endpoint=path, status_code=str(status_code)).observe(duration)
            HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=path, status_code=str(status_code)).inc()
            HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=path).dec()
            logger.error("request_error", method=method, path=path, status=status_code, duration=duration, client_ip=client_ip, request_id=req_id)
            raise
        else:
            duration = time.time() - start
            status_code = response.status_code
            HTTP_REQUEST_DURATION.labels(method=method, endpoint=path, status_code=str(status_code)).observe(duration)
            HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=path, status_code=str(status_code)).inc()
            HTTP_REQUESTS_IN_PROGRESS.labels(method=method, endpoint=path).dec()

            if status_code >= 500:
                logger.error("request_completed", method=method, path=path, status=status_code, duration=duration, client_ip=client_ip, request_id=req_id)
            elif status_code >= 400:
                logger.warning("request_completed", method=method, path=path, status=status_code, duration=duration, client_ip=client_ip, request_id=req_id)
            else:
                logger.info("request_completed", method=method, path=path, status=status_code, duration=round(duration, 4), client_ip=client_ip, request_id=req_id)

            response.headers["X-Request-ID"] = req_id
            return response

    @application.get("/health")
    async def health_check():
        import redis.asyncio as aioredis
        health = {"status": "healthy", "checks": {}}

        try:
            rc = aioredis.from_url(settings.REDIS_URL)
            await rc.ping()
            await rc.aclose()
            health["checks"]["redis"] = "ok"
        except Exception as e:
            health["checks"]["redis"] = f"error: {str(e)}"
            health["status"] = "degraded"

        try:
            from sqlalchemy import text
            from src.database import engine
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            health["checks"]["database"] = "ok"
        except Exception as e:
            health["checks"]["database"] = f"error: {str(e)}"
            health["status"] = "degraded"

        return health

    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(documents_router, prefix="/api/v1")
    application.mount("/metrics", metrics_app)

    return application
