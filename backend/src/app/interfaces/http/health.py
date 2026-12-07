"""GET /health — runtime readiness and FinOps kill-switch status."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.ports.chapters import ChapterCatalog
from app.application.services.call_session import SessionRegistry
from app.infrastructure.persistence.sqlite.repositories import SQLiteFlagRepo
from app.interfaces.http.dependencies import (
    get_chapters,
    get_flag_repo,
    get_registry,
)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(
    flag_repo: Annotated[SQLiteFlagRepo, Depends(get_flag_repo)],
    registry: Annotated[SessionRegistry, Depends(get_registry)],
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
) -> dict[str, Any]:
    return {
        "status": "ok",
        "kill_switch": await flag_repo.is_kill_switch_active(),
        "active_calls": registry.active_count,
        "chapters": [chapter.chapter_id for chapter in chapters.list_all()],
    }
