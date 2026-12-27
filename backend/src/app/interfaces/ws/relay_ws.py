"""WS /ws/relay — thin Twilio ConversationRelay WebSocket shell."""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.application.services.turn_orchestrator import SessionLimitError
from app.domain.models.state import ClientType, Difficulty
from app.infrastructure.twilio.relay_schemas import (
    DtmfFrame,
    ErrorFrame,
    InterruptFrame,
    PromptFrame,
    SetupFrame,
    WebSocketRelaySink,
    parse_inbound_frame,
)
from app.infrastructure.twilio.security import (
    validate_signature_candidates,
    ws_url_candidates,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["relay"])


def _first(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def _parse_difficulty(value: Any, default: Difficulty = Difficulty.MEDIUM) -> Difficulty:
    try:
        return Difficulty(_first(value, default.value).upper())
    except ValueError:
        return default


def _parse_client_type(value: Any, from_number: str) -> ClientType:
    raw = _first(value)
    if raw in {client.value for client in ClientType}:
        return ClientType(raw)
    if from_number.lower().startswith("client:"):
        return ClientType.BROWSER_SDK
    return ClientType.US_PSTN


async def _validate_ws_handshake(websocket: WebSocket) -> bool:
    settings = websocket.app.state.container.settings
    signature = websocket.headers.get("x-twilio-signature", "")
    params = {key: value for key, value in websocket.query_params.items()}
    urls = ws_url_candidates(
        settings.base_url,
        websocket.url.path,
        websocket.url.query,
        str(websocket.url),
    )
    return validate_signature_candidates(urls, params, signature, settings)


@router.websocket("/ws/relay")
async def relay_socket(websocket: WebSocket) -> None:
    """Twilio ConversationRelay handshake and frame dispatch loop."""
    if not await _validate_ws_handshake(websocket):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    try:
        raw_setup = await websocket.receive_json()
    except WebSocketDisconnect:
        return

    parsed_setup = parse_inbound_frame(raw_setup)
    if not isinstance(parsed_setup, SetupFrame):
        await websocket.close(code=1008)
        return

    container = websocket.app.state.container
    orchestrator = container.orchestrator
    sink = WebSocketRelaySink(websocket)

    custom = parsed_setup.customParameters or {}
    call_sid = _first(parsed_setup.callSid, f"CA-{uuid4().hex[:16]}")
    session_id = _first(parsed_setup.sessionId, call_sid)
    from_number = _first(parsed_setup.from_number)
    caller_id = _first(custom.get("caller_id"), from_number or "unknown")
    chapter_id = _first(custom.get("chapter_id")) or None
    story_id = _first(custom.get("story_id")) or None
    client_type = _parse_client_type(custom.get("client_type"), from_number)
    difficulty = _parse_difficulty(custom.get("difficulty"))

    try:
        session = await orchestrator.bootstrap_session(
            call_sid=call_sid,
            session_id=session_id,
            caller_id=caller_id,
            chapter_id=chapter_id,
            story_id=story_id,
            difficulty=difficulty,
            client_type=client_type,
        )
        await orchestrator.start_session(session, sink)
    except SessionLimitError:
        logger.warning("Rejecting relay setup: concurrency cap reached")
        await websocket.close(code=1008)
        return

    try:
        while not session.session_ended:
            try:
                raw_frame = await websocket.receive_json()
            except (WebSocketDisconnect, RuntimeError):
                break
            frame = parse_inbound_frame(raw_frame)
            if session.closing:
                continue
            if isinstance(frame, PromptFrame):
                if frame.last and frame.voicePrompt.strip():
                    await orchestrator.submit_utterance(
                        session, sink, frame.voicePrompt.strip()
                    )
            elif isinstance(frame, InterruptFrame):
                await orchestrator.handle_interrupt(
                    session, frame.utteranceUntilInterrupt
                )
            elif isinstance(frame, DtmfFrame):
                if frame.digit.strip():
                    await orchestrator.handle_dtmf(
                        session, sink, frame.digit.strip()
                    )
            elif isinstance(frame, ErrorFrame):
                logger.warning(
                    "ConversationRelay error frame: code=%s description=%s",
                    frame.code,
                    frame.description,
                )
    finally:
        await orchestrator.cleanup(session)
