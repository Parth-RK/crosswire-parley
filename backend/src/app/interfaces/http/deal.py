"""POST /api/deal/stage-escrow — authenticated, idempotent escrow staging."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.application.ports.repositories import DealSettlementRecord
from app.application.services.call_session import SessionRegistry
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.domain.services.economics import mint_escrow_credentials
from app.infrastructure.persistence.sqlite.repositories import SQLiteDealSettlementRepo
from app.infrastructure.telemetry.ui_token import UITokenSigner
from app.interfaces.http.dependencies import (
    get_deal_repo,
    get_orchestrator,
    get_registry,
    get_ui_token_signer,
)

router = APIRouter(tags=["deal"])


class StageEscrowRequest(BaseModel):
    call_sid: str = Field(min_length=1, max_length=128)
    caller_id: str = Field(min_length=1, max_length=128)
    ui_token: str = Field(min_length=1, max_length=512)
    amount_usd: int = Field(gt=0)
    rail: Literal["escrow", "wire", "crypto", "cash"] = "escrow"


@router.post("/api/deal/stage-escrow")
async def stage_escrow(
    payload: StageEscrowRequest,
    signer: Annotated[UITokenSigner, Depends(get_ui_token_signer)],
    registry: Annotated[SessionRegistry, Depends(get_registry)],
    deal_repo: Annotated[SQLiteDealSettlementRepo, Depends(get_deal_repo)],
    orchestrator: Annotated[TurnOrchestrator, Depends(get_orchestrator)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict[str, Any]:
    """Debit caller budget into an authenticated escrow tranche and mint release PIN."""
    key = (idempotency_key or "").strip()
    if not (8 <= len(key) <= 64):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must be 8 to 64 characters.",
        )

    caller_id = payload.caller_id.strip()
    if not signer.verify(caller_id, payload.ui_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired ui_token.",
        )

    session = registry.get(payload.call_sid.strip())
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active call session not found.",
        )
    if session.caller_id != caller_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Session does not belong to caller_id.",
        )
    if not session.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Call session is no longer active.",
        )

    async with session.state_lock:
        existing = await deal_repo.get_by_idempotency_key(session.call_sid, key)
        if existing is not None:
            remaining = max(
                0,
                session.state.caller_budget_cap_usd - session.state.escrow_staged_usd,
            )
            return {
                "settlement_status": existing.status,
                "escrow_staged_usd": session.state.escrow_staged_usd,
                "remaining_budget_usd": remaining,
                "escrow_ref_short": existing.escrow_ref,
                "escrow_pin": (
                    session.state.escrow_pin
                    if existing.status == "ESCROW_STAGED"
                    else None
                ),
            }

        state = session.state
        if state.escrow_staged_usd + payload.amount_usd > state.caller_budget_cap_usd:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Exceeds authorized budget.",
            )

        new_staged = state.escrow_staged_usd + payload.amount_usd
        ref_short = state.escrow_ref_short
        pin = state.escrow_pin
        if state.required_earnest_usd > 0 and new_staged >= state.required_earnest_usd:
            if not ref_short or not pin:
                ref_short, pin = mint_escrow_credentials()
            next_status = (
                "PAYMENT_VERIFIED"
                if state.settlement_status == "PAYMENT_VERIFIED"
                else "ESCROW_STAGED"
            )
        else:
            if not ref_short:
                ref_short, _ = mint_escrow_credentials()
            next_status = "SHORTFALL"

        await deal_repo.record_settlement(
            DealSettlementRecord(
                call_sid=session.call_sid,
                caller_id=caller_id,
                idempotency_key=key,
                amount_usd=payload.amount_usd,
                rail=payload.rail,
                escrow_ref=ref_short,
                status=next_status,
            )
        )
        session.state = state.model_copy(
            update={
                "escrow_staged_usd": new_staged,
                "payment_rail": payload.rail,
                "settlement_status": next_status,
                "escrow_ref_short": ref_short,
                "escrow_pin": pin,
            }
        )
        remaining = max(0, session.state.caller_budget_cap_usd - new_staged)

    await orchestrator.broadcast_state(session)
    await orchestrator.broadcast_transcript(
        session,
        role="system",
        text=(
            f"[ESCROW STAGED {ref_short} — READ PIN {pin} OR TAP #{pin}#]"
            if pin and next_status == "ESCROW_STAGED"
            else f"[ESCROW PARTIAL HOLD {ref_short} — SHORTFALL REMAINS]"
        ),
    )

    return {
        "settlement_status": next_status,
        "escrow_staged_usd": new_staged,
        "remaining_budget_usd": remaining,
        "escrow_ref_short": ref_short,
        "escrow_pin": pin if next_status == "ESCROW_STAGED" else None,
    }
