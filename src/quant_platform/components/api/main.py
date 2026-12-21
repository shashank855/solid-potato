"""FastAPI application and health endpoints."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from quant_platform.shared.config import get_settings
from quant_platform.shared.db import check_database, create_database_engine
from quant_platform.shared.logging_config import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize and dispose process resources."""

    settings = get_settings()
    configure_logging(settings.log_level)
    app.state.database_engine = create_database_engine()
    logger.info("application_started", extra={"app_env": settings.app_env})
    try:
        yield
    finally:
        app.state.database_engine.dispose()
        logger.info("application_stopped")


def create_app() -> FastAPI:
    """Build the application with explicit lifecycle and health routes."""

    application = FastAPI(
        title="NSE Quant Platform",
        version="0.1.0",
        description="Research and paper trading platform; no real-money execution.",
        lifespan=lifespan,
    )

    @application.get("/health/live", tags=["health"])
    def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/health/ready", tags=["health"])
    def readiness(request: Request) -> dict[str, str]:
        engine = getattr(request.app.state, "database_engine", None)
        if engine is None or not check_database(engine):
            from fastapi import HTTPException

            raise HTTPException(
                status_code=503,
                detail={"status": "not_ready", "database": "unavailable"},
            )
        return {"status": "ok", "database": "available"}

    return application


app = create_app()
