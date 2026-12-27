"""POST /api/verify-intel and GET /api/session-status."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.application.services.verify_artifact import (
    ArtifactNotReleasedError,
    VerifyArtifactService,
)
from app.infrastructure.persistence.sqlite.repositories import SQLiteSessionRepo
from app.interfaces.http.dependencies import get_session_repo, get_verify_service

router = APIRouter(tags=["verify"])


class VerifyIntelRequest(BaseModel):
    caller_id: str = Field(min_length=1, max_length=128)
    submitted_text: str = Field(min_length=1, max_length=2000)
    chapter_id: str | None = Field(default=None, max_length=64)


@router.get("/api/session-status")
async def session_status_endpoint(
    caller_id: Annotated[str, Query(..., min_length=1, max_length=128)],
    session_repo: Annotated[SQLiteSessionRepo, Depends(get_session_repo)],
    chapter_id: Annotated[str | None, Query(max_length=64)] = None,
) -> dict[str, Any]:
    """Report whether caller_id has a released session so the UI survives reloads."""
    record = await session_repo.get_latest_released_session(
        caller_id, chapter_id=chapter_id
    )
    if record is None:
        return {
            "caller_id": caller_id,
            "chapter_id": chapter_id,
            "has_released_session": False,
            "intel_released": False,
            "intel_verified": False,
        }
    raw_story_id = record.final_state.get("session_story_id")
    return {
        "caller_id": record.caller_id,
        "chapter_id": record.chapter_id,
        "story_id": raw_story_id if isinstance(raw_story_id, str) else None,
        "has_released_session": True,
        "call_sid": record.call_sid,
        "difficulty": record.difficulty,
        "call_status": record.call_status,
        "duration_sec": record.duration_sec,
        "intel_released": record.intel_released,
        "intel_verified": record.intel_verified,
    }


@router.post("/api/verify-intel")
async def verify_intel_endpoint(
    payload: VerifyIntelRequest,
    service: Annotated[VerifyArtifactService, Depends(get_verify_service)],
) -> dict[str, Any]:
    """Compare a caller's typed artifact sentence with the session secret."""
    try:
        outcome = await service.verify(
            caller_id=payload.caller_id,
            submitted_text=payload.submitted_text,
            chapter_id=payload.chapter_id,
        )
    except ArtifactNotReleasedError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {
        "verified": outcome.verified,
        "similarity": outcome.similarity,
        "dossier": (
            outcome.dossier.model_dump(mode="json")
            if outcome.dossier is not None
            else None
        ),
    }
