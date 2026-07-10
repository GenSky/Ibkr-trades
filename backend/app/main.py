"""WeatherSniper Trade Journal — FastAPI application.

A private, local-first journal. No analytics, no telemetry, no external
calls except the optional, explicitly-enabled IBKR Flex Web Service sync.
This application never places trades and never connects to an order-entry
API.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import FastAPI

from .api import routes_adjustments, routes_calendar, routes_days, routes_imports, routes_sync
from .config import get_settings
from .db import Base, engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@contextlib.asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    task = None
    if settings.flex_sync_available:
        from .flex_sync import daily_scheduler

        task = asyncio.create_task(daily_scheduler())
        logging.getLogger("flex_sync").info(
            "Flex sync enabled; daily activity import scheduled for %02d:00 %s",
            settings.ibkr_sync_hour,
            settings.calendar_timezone,
        )
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    app = FastAPI(
        title="WeatherSniper Trade Journal",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=_lifespan,
    )

    # Dev/first-run convenience; Alembic migrations are the canonical path
    # (alembic upgrade head) and produce the same schema.
    Base.metadata.create_all(engine)

    app.include_router(routes_imports.router, prefix="/api")
    app.include_router(routes_calendar.router, prefix="/api")
    app.include_router(routes_days.router, prefix="/api")
    app.include_router(routes_adjustments.router, prefix="/api")
    app.include_router(routes_sync.router, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": "weathersniper-trade-journal"}

    return app


app = create_app()
