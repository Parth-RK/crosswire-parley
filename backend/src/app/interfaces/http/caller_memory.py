"""GET /api/caller-memory and POST /api/caller-identity/rotate."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.application.ports.chapters import ChapterCatalog, ChapterNotFoundError
from app.domain.services.identity import relationship_label
from app.infrastructure.persistence.sqlite.repositories import (
    SQLiteFinOpsRepo,
    SQLiteMemoryRepo,
    SQLiteRelationshipRepo,
)
from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.interfaces.http.dependencies import (
    get_chapters,
    get_finops_repo,
    get_memory_repo,
    get_relationship_repo,
    get_rotate_limiter,
)

router = APIRouter(tags=["caller-memory"])


class RotateIdentityRequest(BaseModel):
    previous_caller_id: str = Field(min_length=1, max_length=128)
    chapter_id: str = Field(default="the_broker", min_length=1, max_length=64)


@router.get("/api/caller-memory")
async def get_caller_memory(
    caller_id: Annotated[str, Query(..., min_length=1, max_length=128)],
    chapter_id: Annotated[str, Query(..., min_length=1, max_length=64)],
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
    memory_repo: Annotated[SQLiteMemoryRepo, Depends(get_memory_repo)],
    relationship_repo: Annotated[
        SQLiteRelationshipRepo, Depends(get_relationship_repo)
    ],
    story_id: Annotated[str | None, Query(max_length=64)] = None,
) -> dict[str, Any]:
    """Return ONLY safe public identity/relationship metadata for one caller."""
    try:
        chapter = chapters.get(chapter_id)
    except ChapterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chapter not found.",
        ) from exc

    story = chapter.get_preset_story(story_id) if story_id else chapter.default_story()
    is_custom = story is None and story_id is not None and story_id.startswith("dyn_")
    effective_story_id = (
        story_id if is_custom else (story.story_id if story is not None else None)
    )
    memory_key = (
        f"{chapter.chapter_id}:custom"
        if is_custom
        else chapter.memory_scope_key(story)
    )

    rel = await relationship_repo.get_relationship(caller_id, chapter.chapter_id)
    mem = (
        None
        if is_custom
        else await memory_repo.get_caller_memory(caller_id, memory_key)
    )

    has_unverified_last_lead = bool(
        mem is not None and mem.last_intel_released and not mem.last_intel_verified
    )
    public_verdict = (
        mem.last_verdict_code
        if mem is not None and mem.last_intel_verified
        else (rel.last_verdict_code if rel.last_intel_verified else None)
    )

    return {
        "caller_id": caller_id,
        "chapter_id": chapter.chapter_id,
        "story_id": effective_story_id,
        "is_custom_story": is_custom,
        "known_name": rel.known_name,
        "alias_count": len(rel.claimed_aliases),
        "relationship_stage": rel.relationship_stage.value,
        "relationship_label": relationship_label(rel.relationship_stage),
        "relationship_score": round(rel.relationship_score, 4),
        "total_calls": rel.total_calls,
        "total_attempts": mem.total_attempts if mem is not None else rel.total_calls,
        "wins": mem.wins if mem is not None else rel.wins,
        "last_outcome": mem.last_outcome if mem is not None else rel.last_outcome,
        "last_call_ended_at": (
            mem.last_call_ended_at if mem is not None else rel.last_call_ended_at
        ),
        "last_verdict_code": public_verdict,
        "has_unverified_last_lead": has_unverified_last_lead,
        "can_reset": True,
    }


@router.post("/api/caller-identity/rotate")
async def rotate_caller_identity(
    request: Request,
    payload: RotateIdentityRequest,
    finops_repo: Annotated[SQLiteFinOpsRepo, Depends(get_finops_repo)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rotate_limiter)],
) -> dict[str, Any]:
    """Issue a fresh burner caller_id while preserving today's FinOps quota."""
    client_ip = request.client.host if request.client else "unknown"
    if not await limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Identity rotation rate limit exceeded; try again later.",
        )

    previous_id = payload.previous_caller_id.strip()
    if not previous_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="previous_caller_id cannot be blank.",
        )

    new_caller_id = f"browser-{uuid4()}"
    await finops_repo.copy_daily_seconds(previous_id, new_caller_id)
    return {
        "new_caller_id": new_caller_id,
        "finops_preserved": True,
    }
