"""POST /api/custom-story — rate-limited on-demand StoryPack generation."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.application.ports.chapters import ChapterNotFoundError
from app.application.services.story_resolver import (
    GenerateStoryService,
    StoryGenerationDisabledError,
    StoryValidationError,
    serialize_public_story,
)
from app.infrastructure.persistence.sqlite.repositories import SQLiteFlagRepo
from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.interfaces.http.dependencies import (
    get_flag_repo,
    get_generate_story_service,
    get_story_limiter,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["stories"])


class CustomStoryRequest(BaseModel):
    chapter_id: str = Field(min_length=1, max_length=64)
    caller_id: str = Field(min_length=1, max_length=128)
    prompt_seed: str = Field(min_length=1, max_length=200)


@router.post("/api/custom-story")
async def create_custom_story(
    request: Request,
    payload: CustomStoryRequest,
    flag_repo: Annotated[SQLiteFlagRepo, Depends(get_flag_repo)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_story_limiter)],
    service: Annotated[GenerateStoryService, Depends(get_generate_story_service)],
) -> dict[str, Any]:
    """Generate and persist a caller-scoped custom plot, returning ONLY public fields."""
    if await flag_repo.is_kill_switch_active():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Story generation is temporarily disabled.",
        )

    client_ip = request.client.host if request.client else "unknown"
    if not await limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Custom story rate limit exceeded; try again later.",
        )

    caller_id = payload.caller_id.strip()
    if not caller_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="caller_id cannot be blank.",
        )

    try:
        pack, expires_at = await service.generate(
            chapter_id=payload.chapter_id.strip(),
            caller_id=caller_id,
            prompt_seed=payload.prompt_seed,
        )
    except ChapterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chapter not found.",
        ) from exc
    except StoryGenerationDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except StoryValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        logger.exception("Custom story generation failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not generate a valid story right now. Try another premise.",
        ) from exc

    public_story = serialize_public_story(pack)
    public_story["expires_at"] = expires_at
    return public_story
