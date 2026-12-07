"""POST /twilio/usage-trigger — $10 soft alert / $18 persistent kill switch."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from app.bootstrap.config import Settings
from app.infrastructure.persistence.sqlite.repositories import SQLiteFlagRepo
from app.interfaces.http.dependencies import (
    get_flag_repo,
    get_settings,
    require_twilio_signature,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["finops"])


def _parse_usd(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace("$", "").replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


@router.post(
    "/twilio/usage-trigger",
    status_code=204,
    dependencies=[Depends(require_twilio_signature)],
)
async def usage_trigger(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    flag_repo: Annotated[SQLiteFlagRepo, Depends(get_flag_repo)],
) -> Response:
    """Trip the persistent kill switch when Twilio reports high spend."""
    form = await request.form()
    trigger_value = _parse_usd(form.get("TriggerValue"))
    if trigger_value is None:
        trigger_value = _parse_usd(form.get("CurrentValue"))

    if trigger_value is None:
        logger.info("Usage trigger webhook without a numeric TriggerValue/CurrentValue")
        return Response(status_code=204)

    if trigger_value >= settings.usage_kill_switch_usd:
        await flag_repo.set_kill_switch(True)
        logger.critical(
            "Usage kill switch ACTIVE: TriggerValue=$%.2f >= $%.2f",
            trigger_value,
            settings.usage_kill_switch_usd,
        )
    elif trigger_value >= settings.usage_alert_usd:
        logger.warning(
            "Usage soft alert: TriggerValue=$%.2f >= $%.2f",
            trigger_value,
            settings.usage_alert_usd,
        )
    else:
        logger.info("Usage trigger below alert threshold: $%.2f", trigger_value)

    return Response(status_code=204)
