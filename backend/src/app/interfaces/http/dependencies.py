"""FastAPI Depends() accessors pulling wired services from app.state.container."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.application.ports.chapters import ChapterCatalog
from app.application.services.call_session import SessionRegistry
from app.application.services.finops_guard import FinOpsGuard
from app.application.services.story_resolver import GenerateStoryService, StoryResolver
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.application.services.verify_artifact import VerifyArtifactService
from app.bootstrap.config import Settings
from app.bootstrap.container import AppContainer
from app.infrastructure.persistence.sqlite.repositories import (
    SQLiteDealSettlementRepo,
    SQLiteFinOpsRepo,
    SQLiteFlagRepo,
    SQLiteMemoryRepo,
    SQLiteRelationshipRepo,
    SQLiteSessionRepo,
)
from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.infrastructure.telemetry.ui_token import UITokenSigner
from app.infrastructure.twilio.security import (
    http_url_candidates,
    validate_signature_candidates,
)
from app.infrastructure.twilio.token_issuer import TwilioTokenIssuer

logger = logging.getLogger(__name__)


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_settings(container: Annotated[AppContainer, Depends(get_container)]) -> Settings:
    return container.settings


def get_chapters(
    container: Annotated[AppContainer, Depends(get_container)],
) -> ChapterCatalog:
    return container.chapters


def get_finops_guard(
    container: Annotated[AppContainer, Depends(get_container)],
) -> FinOpsGuard:
    return container.finops_guard


def get_verify_service(
    container: Annotated[AppContainer, Depends(get_container)],
) -> VerifyArtifactService:
    return container.verify_artifact


def get_story_resolver(
    container: Annotated[AppContainer, Depends(get_container)],
) -> StoryResolver:
    return container.story_resolver


def get_generate_story_service(
    container: Annotated[AppContainer, Depends(get_container)],
) -> GenerateStoryService:
    return container.generate_story


def get_story_limiter(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SlidingWindowRateLimiter:
    return container.story_limiter


def get_session_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteSessionRepo:
    return container.session_repo


def get_memory_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteMemoryRepo:
    return container.memory_repo


def get_relationship_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteRelationshipRepo:
    return container.relationship_repo


def get_finops_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteFinOpsRepo:
    return container.finops_repo


def get_rotate_limiter(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SlidingWindowRateLimiter:
    return container.rotate_limiter


def get_flag_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteFlagRepo:
    return container.flag_repo


def get_deal_repo(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SQLiteDealSettlementRepo:
    return container.deal_repo


def get_orchestrator(
    container: Annotated[AppContainer, Depends(get_container)],
) -> TurnOrchestrator:
    return container.orchestrator


def get_registry(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SessionRegistry:
    return container.registry


def get_token_limiter(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SlidingWindowRateLimiter:
    return container.token_limiter


def get_token_issuer(
    container: Annotated[AppContainer, Depends(get_container)],
) -> TwilioTokenIssuer:
    return container.token_issuer


def get_ui_token_signer(
    container: Annotated[AppContainer, Depends(get_container)],
) -> UITokenSigner:
    return container.ui_token_signer


async def require_twilio_signature(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Reject unsigned or forged Twilio webhook requests in production."""
    if not settings.enforce_signatures:
        return

    signature = request.headers.get("X-Twilio-Signature", "")
    params: dict[str, str] = {
        key: value for key, value in request.query_params.items()
    }
    if request.method in {"POST", "PUT", "PATCH"}:
        try:
            form = await request.form()
            params.update({key: str(value) for key, value in form.items()})
        except (ValueError, RuntimeError, OSError) as exc:
            logger.debug("Skipping form parsing during signature check: %s", exc)

    urls = http_url_candidates(
        settings.base_url,
        request.url.path,
        request.url.query,
        str(request.url),
    )
    if not validate_signature_candidates(urls, params, signature, settings):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing X-Twilio-Signature",
        )
