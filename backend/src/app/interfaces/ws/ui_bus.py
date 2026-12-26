"""In-memory pub/sub broadcasting state diffs per caller_id."""

from __future__ import annotations

from typing import Any

from fastapi import WebSocketDisconnect


class UIHub:
    """Fan-out bus implementing UIEventBus for ``/ws/ui/{caller_id}``."""

    # shortcut: single-process memory state; keep uvicorn at --workers 1.
    def __init__(self) -> None:
        self._connections: dict[str, set[Any]] = {}

    async def connect(self, caller_id: str, websocket: Any) -> None:
        self._connections.setdefault(caller_id, set()).add(websocket)

    async def disconnect(self, caller_id: str, websocket: Any) -> None:
        connections = self._connections.get(caller_id)
        if not connections:
            return
        connections.discard(websocket)
        if not connections:
            self._connections.pop(caller_id, None)

    async def broadcast(self, caller_id: str, payload: dict[str, Any]) -> None:
        connections = list(self._connections.get(caller_id, ()))
        for websocket in connections:
            try:
                await websocket.send_json(payload)
            except (WebSocketDisconnect, RuntimeError, OSError):  # dead sockets must not break the call
                await self.disconnect(caller_id, websocket)

    def connection_count(self, caller_id: str) -> int:
        return len(self._connections.get(caller_id, ()))
