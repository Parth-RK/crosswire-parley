"""WS /ws/ui/{caller_id} — read-only companion UI state stream."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["ui"])


@router.websocket("/ws/ui/{caller_id}")
async def ui_socket(websocket: WebSocket, caller_id: str) -> None:
    """Attach a browser to a caller's live state stream."""
    await websocket.accept()
    container = websocket.app.state.container
    hub = container.ui_hub
    registry = container.registry

    await hub.connect(caller_id, websocket)
    session = registry.get_by_caller(caller_id)
    if session is not None:
        await websocket.send_json(session.state.to_ui_event().model_dump(mode="json"))

    try:
        while True:
            await websocket.receive_text()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await hub.disconnect(caller_id, websocket)
