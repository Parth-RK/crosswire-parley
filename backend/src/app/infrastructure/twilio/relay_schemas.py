"""Pydantic ConversationRelay WebSocket frames and WebSocketRelaySink adapter."""

from __future__ import annotations

import json
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class WebSocketLike(Protocol):
    async def send_json(self, data: Any) -> None: ...

    async def receive_json(self) -> Any: ...

    async def close(self, code: int = 1000) -> None: ...


# ------------------------------------------------------------ Outbound Frames


class TextFrame(BaseModel):
    """Outbound ConversationRelay ``text`` frame (prevents Twilio 64107)."""

    type: Literal["text"] = "text"
    token: str
    last: bool
    lang: str | None = None
    interruptible: bool = True
    preemptible: bool = True


class EndFrame(BaseModel):
    """Outbound ConversationRelay ``end`` frame."""

    type: Literal["end"] = "end"
    handoffData: str


# ------------------------------------------------------------- Inbound Frames


class SetupFrame(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["setup"]
    sessionId: str = ""
    callSid: str = ""
    from_number: str = Field(default="", alias="from")
    customParameters: dict[str, Any] = Field(default_factory=dict)


class PromptFrame(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["prompt"]
    voicePrompt: str = ""
    last: bool = False
    lang: str | None = None
    turnState: str | None = None


class InterruptFrame(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["interrupt"]
    utteranceUntilInterrupt: str = ""
    durationUntilInterruptMs: int | None = None


class DtmfFrame(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["dtmf"]
    digit: str = ""


class ErrorFrame(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: Literal["error"]
    code: str | int | None = None
    description: str | None = None


InboundFrame = SetupFrame | PromptFrame | InterruptFrame | DtmfFrame | ErrorFrame


def parse_inbound_frame(raw: Any) -> InboundFrame | None:
    """Validate an inbound ConversationRelay JSON payload into a typed frame."""
    if not isinstance(raw, dict):
        return None
    frame_type = raw.get("type")
    if frame_type == "setup":
        return SetupFrame.model_validate(raw)
    if frame_type == "prompt":
        return PromptFrame.model_validate(raw)
    if frame_type == "interrupt":
        return InterruptFrame.model_validate(raw)
    if frame_type == "dtmf":
        return DtmfFrame.model_validate(raw)
    if frame_type == "error":
        return ErrorFrame.model_validate(raw)
    return None


class WebSocketRelaySink:
    """RelaySink adapter writing strictly typed ConversationRelay frames."""

    def __init__(self, websocket: WebSocketLike) -> None:
        self._ws = websocket

    async def send_text(
        self,
        token: str,
        *,
        last: bool,
        lang: str | None = None,
        interruptible: bool = True,
        preemptible: bool = True,
    ) -> None:
        if not last and not token:
            return
        frame = TextFrame(
            token=token,
            last=last,
            lang=lang,
            interruptible=interruptible,
            preemptible=preemptible,
        )
        await self._ws.send_json(frame.model_dump(exclude_none=True))

    async def end_call(self, handoff_data: dict[str, Any]) -> None:
        frame = EndFrame(handoffData=json.dumps(handoff_data))
        await self._ws.send_json(frame.model_dump(exclude_none=True))

    async def close(self) -> None:
        await self._ws.close()
