"""POST /api/verify-intel — fuzzy artifact check and Dossier response."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.application.services.verify_artifact import (
    ArtifactNotReleasedError,
    VerifyArtifactService,
)
from app.interfaces.http.dependencies import get_verify_service

router = APIRouter(tags=["verify"])


class VerifyIntelRequest(BaseModel):
    caller_id: str = Field(min_length=1, max_length=128)
    submitted_text: str = Field(min_length=1, max_length=2000)
    chapter_id: str | None = Field(default=None, max_length=64)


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
        "dossier": outcome.dossier.model_dump(mode="json"),
    }
