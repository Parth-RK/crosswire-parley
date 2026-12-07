"""Transport port protocols for voice relay and companion UI bus."""

from __future__ import annotations

from typing import Any, Protocol


class RelaySink(Protocol):
    """Outbound voice/text channel (Twilio ConversationRelay WS or CLI stdout)."""

    async def send_text(
        self,
        token: str,
        *,
        last: bool,
        lang: str | None = None,
        interruptible: bool = True,
        preemptible: bool = True,
    ) -> None: ...

    async def end_call(self, handoff_data: dict[str, Any]) -> None: ...

    async def close(self) -> None: ...


class UIEventBus(Protocol):
    """Real-time state diff publisher for the companion web UI."""

    async def broadcast(self, caller_id: str, payload: dict[str, Any]) -> None: ...
