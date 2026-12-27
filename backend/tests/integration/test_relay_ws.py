"""T1-TERM-02 — full mock ConversationRelay WebSocket lifecycle & signature check."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from tests.conftest import FakeLLMGateway

from app.bootstrap.config import Settings
from app.main import create_app


def _make_settings(tmp_path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "sqlite_path": tmp_path / "relay-ws.db",
        "environment": "development",
    }
    values.update(overrides)
    return Settings(**values)


def test_relay_rejects_bad_websocket_signature(tmp_path) -> None:
    settings = _make_settings(
        tmp_path,
        environment="production",
        public_host="example.com",
        twilio_auth_token="test-auth-token",
    )
    app = create_app(settings, llm=FakeLLMGateway())
    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect) as excinfo,
        client.websocket_connect("/ws/relay"),
    ):
        pass
    assert excinfo.value.code == 1008


def test_ui_websocket_rejects_missing_and_mismatched_tokens(tmp_path) -> None:
    app = create_app(
        _make_settings(tmp_path, ui_token_secret="test-ui-secret"),
        llm=FakeLLMGateway(),
    )
    with TestClient(app) as client:
        with (
            pytest.raises(WebSocketDisconnect) as missing_exc,
            client.websocket_connect("/ws/ui/browser-ws"),
        ):
            pass
        assert missing_exc.value.code == 1008

        wrong_token, _ = app.state.container.ui_token_signer.issue("other-caller")
        with (
            pytest.raises(WebSocketDisconnect) as mismatch_exc,
            client.websocket_connect(f"/ws/ui/browser-ws?token={wrong_token}"),
        ):
            pass
        assert mismatch_exc.value.code == 1008

        signer = app.state.container.ui_token_signer
        valid_tok, exp = signer.issue("browser-ws", now=1000)
        assert signer.verify("browser-ws", valid_tok, now=1000) is True
        assert signer.verify("browser-ws", valid_tok, now=exp + 1) is False
        assert signer.verify("browser-ws", f"{exp}.tampered", now=1000) is False
        assert signer.verify("browser-ws", "nodot", now=1000) is False
        assert signer.verify("browser-ws", "².x", now=1000) is False
        assert signer.verify("browser-ws", "9999999999.é", now=1000) is False
        assert signer.verify("browser-ws", "9" * 4301 + ".x", now=1000) is False


def test_relay_websocket_roundtrip_and_ui_bus(tmp_path) -> None:
    app = create_app(
        _make_settings(tmp_path, ui_token_secret="test-ui-secret"),
        llm=FakeLLMGateway(tokens=("Fifty grand? ",)),
    )
    with TestClient(app) as client:
        ui_token, _ = app.state.container.ui_token_signer.issue("browser-ws")
        with (
            client.websocket_connect(f"/ws/ui/browser-ws?token={ui_token}") as ui_ws,
            client.websocket_connect("/ws/relay") as relay_ws,
        ):
            relay_ws.send_json(
                {
                    "type": "setup",
                    "sessionId": "VX-1",
                    "callSid": "CA-WS-1",
                    "from": "client:browser-ws",
                    "customParameters": {
                        "chapter_id": "the_broker",
                        "difficulty": "EASY",
                        "caller_id": "browser-ws",
                        "client_type": "browser_sdk",
                    },
                }
            )
            initial_ui = ui_ws.receive_json()
            assert initial_ui["event"] == "STATE_UPDATE"
            assert initial_ui["chapter_id"] == "the_broker"
            assert initial_ui["time_limit_sec"] == 180
            opening_transcript = ui_ws.receive_json()
            assert opening_transcript["event"] == "TRANSCRIPT"
            assert opening_transcript["role"] == "npc"

            relay_ws.send_json(
                {
                    "type": "prompt",
                    "voicePrompt": "I can wire fifty grand right now.",
                    "last": True,
                    "turnState": "end",
                }
            )

            frames: list[dict[str, Any]] = []
            while True:
                frame = relay_ws.receive_json()
                frames.append(frame)
                if frame.get("type") == "text" and frame.get("last"):
                    break

            ui_events: list[dict[str, Any]] = []
            updated_ui: dict[str, Any] = {}
            seen_caller = False
            seen_npc = False
            for _ in range(10):
                event = ui_ws.receive_json()
                ui_events.append(event)
                if event.get("event") == "STATE_UPDATE" and event.get("turn_count") == 1:
                    updated_ui = event
                elif event.get("event") == "TRANSCRIPT":
                    if event.get("role") == "caller":
                        seen_caller = True
                    elif event.get("role") == "npc":
                        seen_npc = True
                if updated_ui and seen_caller and seen_npc:
                    break

            assert updated_ui.get("turn_count") == 1
            assert updated_ui.get("eval_seq") == 1
            assert updated_ui.get("last_move") == "OFFER_OR_CONCESSION"
            assert updated_ui.get("last_intent") == "OFFER_OR_CONCESSION"
            assert updated_ui.get("last_delta") is not None
            assert updated_ui.get("evaluation_failed") is False
            assert seen_caller
            assert seen_npc

    text_frames = [frame for frame in frames if frame.get("type") == "text"]
    assert text_frames[0]["token"] == "Fifty grand? "
    assert text_frames[0]["lang"] == "multi"
    assert text_frames[-1]["last"] is True


async def test_websocket_relay_sink_drains_final_utterance_before_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.infrastructure.twilio import relay_schemas

    events: list[Any] = []

    class _FakeWS:
        async def send_json(self, data: dict[str, Any]) -> None:
            events.append(("send", data["type"]))

        async def close(self) -> None:
            events.append(("close", None))

    async def _fake_sleep(seconds: float) -> None:
        events.append(("sleep", round(seconds, 2)))

    monkeypatch.setattr(relay_schemas.asyncio, "sleep", _fake_sleep)
    sink = relay_schemas.WebSocketRelaySink(_FakeWS())
    await sink.send_text(
        "Deal. Write this down: the red ledger is under pier nine.",
        last=True,
        lang="multi",
        interruptible=False,
        preemptible=False,
    )
    await sink.end_call({"call_status": "WON"})
    await sink.close()

    assert events[0] == ("send", "text")
    assert events[1][0] == "sleep" and events[1][1] >= 3.0
    assert events[2] == ("send", "end")
    assert events[3] == ("sleep", 1.5)
    assert events[4] == ("close", None)
