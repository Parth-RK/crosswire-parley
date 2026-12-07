"""GET /token — IP rate-limited Twilio Voice JS SDK AccessToken."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.infrastructure.twilio.token_issuer import (
    TwilioNotConfiguredError,
    TwilioTokenIssuer,
)
from app.interfaces.http.dependencies import get_token_issuer, get_token_limiter

router = APIRouter(tags=["token"])

MAX_IDENTITY_LENGTH = 128


@router.get("/token")
async def token(
    request: Request,
    caller_id: Annotated[str, Query(..., min_length=1, max_length=MAX_IDENTITY_LENGTH)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_token_limiter)],
    issuer: Annotated[TwilioTokenIssuer, Depends(get_token_issuer)],
) -> dict[str, str]:
    """Mint a short-lived VoiceGrant JWT for the Browser SDK."""
    client_ip = request.client.host if request.client else "unknown"
    if not await limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Token rate limit exceeded; try again later",
        )

    try:
        issued = issuer.issue(caller_id)
    except TwilioNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {"token": issued.token, "identity": issued.identity}
