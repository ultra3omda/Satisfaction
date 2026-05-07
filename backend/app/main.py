"""FastAPI application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import (
    auth,
    clients,
    contacts,
    cycle_actions,
    cycles,
    decisions,
    departments,
    imports,
    invitations,
    public,
    responses,
    templates,
    users,
)
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=get_settings().log_level,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    logger.info("starting %s in %s mode", settings.app_name, settings.app_env)
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()
        logger.info("application stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Système autonome d'enquêtes de satisfaction client — MEDIANET.",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_base_url, "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(departments.router)
    app.include_router(imports.router)
    app.include_router(clients.router)
    app.include_router(contacts.router)
    app.include_router(templates.router)
    app.include_router(decisions.router)
    app.include_router(cycles.router)
    app.include_router(cycle_actions.router)
    app.include_router(invitations.router)
    app.include_router(responses.router)
    app.include_router(public.router)

    @app.get("/api/health", tags=["health"])
    async def health():
        return {"status": "ok", "app": settings.app_name, "env": settings.app_env}

    @app.get("/", include_in_schema=False)
    async def root():
        return {"app": settings.app_name, "docs": "/docs", "health": "/api/health"}

    return app


app = create_app()
