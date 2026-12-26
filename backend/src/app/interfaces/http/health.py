"""GET /health — runtime readiness and FinOps kill-switch status."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.ports.chapters import ChapterCatalog
from app.application.services.call_session import SessionRegistry
from app.bootstrap.config import Settings
from app.infrastructure.persistence.sqlite.repositories import SQLiteFlagRepo
from app.infrastructure.twilio.token_issuer import TwilioTokenIssuer
from app.interfaces.http.dependencies import (
    get_chapters,
    get_flag_repo,
    get_registry,
    get_settings,
    get_token_issuer,
)

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(
    flag_repo: Annotated[SQLiteFlagRepo, Depends(get_flag_repo)],
    registry: Annotated[SessionRegistry, Depends(get_registry)],
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
    settings: Annotated[Settings, Depends(get_settings)],
    token_issuer: Annotated[TwilioTokenIssuer, Depends(get_token_issuer)],
) -> dict[str, Any]:
    return {
        "status": "ok",
        "kill_switch": await flag_repo.is_kill_switch_active(),
        "active_calls": registry.active_count,
        "chapters": [chapter.chapter_id for chapter in chapters.list_all()],
        "enforce_signatures": settings.enforce_signatures,
        "usage_alert_usd": settings.usage_alert_usd,
        "usage_kill_switch_usd": settings.usage_kill_switch_usd,
        "twilio_configured": token_issuer.is_configured,
    }
