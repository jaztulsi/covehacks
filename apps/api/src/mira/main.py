"""App factory, lifespan, router mounting."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mira.api import auth, chat, events, jobs, patients
from mira.bootstrap import bootstrap
from mira.config import get_settings
from mira.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    components = await bootstrap(get_settings())
    app.state.planner = components.planner
    app.state.components = components
    yield
    if components.db_engine is not None:
        await components.db_engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    app = FastAPI(title="mira-api", version="0.1.0", lifespan=lifespan)

    for router in (chat.router, patients.router, events.router, jobs.router, auth.router):
        app.include_router(router, prefix="/v1")

    @app.get("/health")
    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
