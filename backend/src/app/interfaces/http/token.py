"""GET /token — IP rate-limited Twilio Voice JS SDK AccessToken."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.infrastructure.telemetry.rate_limiter import SlidingWindowRateLimiter
from app.infrastructure.telemetry.ui_token import UITokenSigner
from app.infrastructure.twilio.token_issuer import (
    TwilioNotConfiguredError,
    TwilioTokenIssuer,
)
from app.interfaces.http.dependencies import (
    get_token_issuer,
    get_token_limiter,
    get_ui_token_signer,
)

router = APIRouter(tags=["token"])

MAX_IDENTITY_LENGTH = 128


@router.get("/token")
async def token(
    request: Request,
    caller_id: Annotated[str, Query(..., min_length=1, max_length=MAX_IDENTITY_LENGTH)],
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_token_limiter)],
    issuer: Annotated[TwilioTokenIssuer, Depends(get_token_issuer)],
    ui_signer: Annotated[UITokenSigner, Depends(get_ui_token_signer)],
) -> dict[str, str | int]:
    """Mint a short-lived VoiceGrant JWT and UI WebSocket token for the Browser SDK."""
    caller_id = caller_id.strip()
    if not caller_id or caller_id.startswith("+"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone-number or blank caller IDs cannot request browser tokens",
        )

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

    ui_token, ui_token_expires_at = ui_signer.issue(caller_id)
    return {
        "token": issued.token,
        "identity": issued.identity,
        "ui_token": ui_token,
        "ui_token_expires_at": ui_token_expires_at,
    }
