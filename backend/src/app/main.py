"""FastAPI entrypoint + lifespan (Composition Root + static SPA mount)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.application.ports.chapters import ChapterCatalog
from app.application.ports.llm import LLMGateway
from app.bootstrap.config import Settings, get_settings
from app.bootstrap.container import AppContainer
from app.interfaces.http import (
    caller_memory,
    chapters,
    custom_story,
    deal,
    finops,
    health,
    token,
    twiml,
    verify,
)
from app.interfaces.ws import relay_ws, ui_ws


def _resolve_static_dir() -> Path | None:
    candidates = (
        Path("static"),
        Path(__file__).resolve().parents[2] / "static",
        Path(__file__).resolve().parents[3] / "static",
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def create_app(
    settings: Settings | None = None,
    *,
    llm: LLMGateway | None = None,
    chapters_catalog: ChapterCatalog | None = None,
) -> FastAPI:
    """Build an isolated FastAPI app wired through AppContainer."""
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container = await AppContainer.create(
            resolved, llm=llm, chapters=chapters_catalog
        )
        app.state.container = container
        try:
            yield
        finally:
            await container.close()

    app = FastAPI(title="Crosswire Parley", version="0.2.0", lifespan=lifespan)

    app.include_router(health.router)
    app.include_router(chapters.router)
    app.include_router(caller_memory.router)
    app.include_router(custom_story.router)
    app.include_router(deal.router)
    app.include_router(finops.router)
    app.include_router(twiml.router)
    app.include_router(token.router)
    app.include_router(verify.router)
    app.include_router(ui_ws.router)
    app.include_router(relay_ws.router)

    static_dir = _resolve_static_dir()
    if static_dir is not None:
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="spa")

    return app


app = create_app()
