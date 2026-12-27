"""T1-FIN-01/02, T1-SEC-01 + HTTP controller contract tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from tests.conftest import FakeLLMGateway
from twilio.request_validator import RequestValidator

from app.bootstrap.config import Settings
from app.main import create_app


def make_settings(tmp_path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "public_host": "localhost:8000",
        "sqlite_path": tmp_path / "broker-http.db",
        "environment": "development",
    }
    values.update(overrides)
    return Settings(**values)


@asynccontextmanager
async def running_app(
    settings: Settings, llm: Any | None = None
) -> AsyncIterator[tuple[Any, httpx.AsyncClient]]:
    app = create_app(settings, llm=llm or FakeLLMGateway())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            yield app, client


@pytest.fixture
async def dev_app(tmp_path) -> AsyncIterator[tuple[Any, httpx.AsyncClient]]:
    async with running_app(make_settings(tmp_path)) as pair:
        yield pair


async def test_health_and_chapters_endpoints(dev_app) -> None:
    _app, client = dev_app
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "kill_switch": False,
        "active_calls": 0,
        "chapters": ["the_broker"],
        "enforce_signatures": False,
        "usage_alert_usd": 10.0,
        "usage_kill_switch_usd": 18.0,
        "twilio_configured": False,
    }

    chapters = await client.get("/api/chapters")
    assert chapters.status_code == 200
    payload = chapters.json()
    assert payload["default_chapter_id"] == "the_broker"
    assert payload["chapters"][0]["title"] == "The Broker"
    assert set(payload["chapters"][0]["difficulties"]) == {
        "EASY",
        "MEDIUM",
        "HARD",
        "HELL",
    }


async def test_twiml_renders_locked_conversation_relay_template(dev_app) -> None:
    _, client = dev_app
    response = await client.post(
        "/twiml",
        data={
            "CallSid": "CA-VALID",
            "From": "client:browser-user",
            "caller_id": "browser-user",
            "chapter_id": "the_broker",
            "difficulty": "HELL",
            "client_type": "browser_sdk",
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    body = response.text
    assert "<ConversationRelay" in body
    assert 'ttsProvider="ElevenLabs"' in body
    assert "voice=" not in body
    assert 'transcriptionProvider="Deepgram"' in body
    assert 'speechModel="nova-3-general"' in body
    assert 'language="multi"' in body
    assert 'eotThreshold="0.8"' in body
    assert 'turnMinSilence="300"' in body
    assert 'dtmfDetection="true"' in body
    assert "wss://localhost:8000/ws/relay" in body
    assert "https://localhost:8000/twilio/call-status" in body
    assert 'name="chapter_id" value="the_broker"' in body
    assert 'name="difficulty" value="HELL"' in body
    assert 'name="client_type" value="browser_sdk"' in body
    assert "Aight, you got seven minutes" in body


async def test_twiml_omits_placeholder_voice_and_emits_real_voice(dev_app) -> None:
    app, client = dev_app
    settings = app.state.container.settings
    form = {
        "CallSid": "CA-VOICE-TEST",
        "From": "client:browser-user",
        "caller_id": "browser-user",
        "chapter_id": "the_broker",
        "difficulty": "MEDIUM",
        "client_type": "browser_sdk",
    }

    settings.voice_id_medium = "xxxxxxxx-v4-1.08_0.45_0.80"
    placeholder_res = await client.post("/twiml", data=form)
    assert placeholder_res.status_code == 200
    assert 'ttsProvider="ElevenLabs"' in placeholder_res.text
    assert "voice=" not in placeholder_res.text

    settings.voice_id_medium = "abc123-v4-1.08_0.45_0.80"
    real_res = await client.post("/twiml", data=form)
    assert real_res.status_code == 200
    assert 'voice="abc123-v4-1.08_0.45_0.80"' in real_res.text


async def test_twiml_defaults_pstn_to_medium_and_voice_alias(dev_app) -> None:
    _, client = dev_app
    response = await client.post(
        "/twiml",
        data={"CallSid": "CA-PSTN", "From": "+14155550199"},
    )
    assert response.status_code == 200
    assert 'name="difficulty" value="MEDIUM"' in response.text
    assert 'name="client_type" value="us_pstn"' in response.text

    alias = await client.post(
        "/voice",
        data={"CallSid": "CA-VOICE", "From": "+14155550198"},
    )
    assert alias.status_code == 200
    assert "<ConversationRelay" in alias.text


async def test_twiml_blocks_kill_switch_daily_cap_and_concurrency_cap(
    dev_app,
) -> None:
    app, client = dev_app
    container = app.state.container

    await container.flag_repo.set_kill_switch(True)
    killed = await client.post("/twiml", data={"CallSid": "CA-KILL", "From": "+1"})
    assert "Line burned. Try again tomorrow." in killed.text
    await container.flag_repo.set_kill_switch(False)

    await container.finops_repo.add_daily_seconds("+14155550111", 600)
    capped = await client.post(
        "/twiml", data={"CallSid": "CA-CAP", "From": "+14155550111"}
    )
    assert "Line burned. Try again tomorrow." in capped.text

    container.registry._sessions["CA-EXISTING"] = object()  # type: ignore[assignment]
    container.registry.max_concurrent = 1
    # FinOpsGuard reads max_concurrent from its own config; update both for test.
    container.finops_guard._max_concurrent = 1
    busy = await client.post(
        "/twiml", data={"CallSid": "CA-NEW", "From": "+14155550112"}
    )
    assert "Line burned. Try again tomorrow." in busy.text


async def test_usage_trigger_trips_persistent_kill_switch(dev_app) -> None:
    app, client = dev_app
    container = app.state.container

    alert = await client.post(
        "/twilio/usage-trigger", data={"TriggerValue": "10.50"}
    )
    assert alert.status_code == 204
    assert await container.flag_repo.is_kill_switch_active() is False

    kill = await client.post(
        "/twilio/usage-trigger", data={"TriggerValue": "18.00"}
    )
    assert kill.status_code == 204
    assert await container.flag_repo.is_kill_switch_active() is True


async def test_call_status_records_duration_once(dev_app) -> None:
    app, client = dev_app
    container = app.state.container
    await container.session_repo.create_session(
        call_sid="CA-STATUS",
        caller_id="+14155550123",
        chapter_id="the_broker",
        client_type="us_pstn",
        difficulty="MEDIUM",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )
    container.registry._sessions["CA-STATUS"] = object()  # type: ignore[assignment]

    first = await client.post(
        "/twilio/call-status",
        data={"CallSid": "CA-STATUS", "CallDuration": "95"},
    )
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("application/xml")
    assert "<Hangup/>" in first.text
    assert await container.finops_repo.get_daily_seconds_used("+14155550123") == 95
    assert container.registry.get("CA-STATUS") is None


async def test_token_returns_voice_grant_and_rate_limits(tmp_path) -> None:
    settings = make_settings(
        tmp_path,
        token_rate_limit_per_hour=2,
        twilio_account_sid="AC" + "0" * 32,
        twilio_api_key_sid="SK" + "1" * 32,
        twilio_api_key_secret="secret",
        twilio_twiml_app_sid="AP" + "2" * 32,
    )
    async with running_app(settings) as (_, client):
        first = await client.get("/token", params={"caller_id": "browser-1"})
        second = await client.get("/token", params={"caller_id": "browser-1"})
        third = await client.get("/token", params={"caller_id": "browser-1"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["token"].count(".") == 2
    assert first.json()["ui_token"].count(".") == 1
    assert third.status_code == 429

    async with running_app(settings) as (_, pstn_client):
        blocked = await pstn_client.get("/token", params={"caller_id": "+14155550199"})
        assert blocked.status_code == 400
        padded = await pstn_client.get("/token", params={"caller_id": " +14155550199"})
        assert padded.status_code == 400
        blank = await pstn_client.get("/token", params={"caller_id": "   "})
        assert blank.status_code == 400


async def test_verify_intel_endpoint_roundtrip(dev_app) -> None:
    app, client = dev_app
    container = app.state.container
    caller_id = "browser-verifier"
    await container.session_repo.create_session(
        call_sid="CA-VERIFY",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="EASY",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )
    await container.session_repo.set_intel_released("CA-VERIFY")
    await container.session_repo.finalize_session(
        "CA-VERIFY",
        call_status="WON",
        duration_sec=148,
        intel_released=True,
        final_state={
            "tactic_history": ["CALIBRATED_QUESTION", "RELEASE_INTEL"],
            "suspicion": 0.28,
            "leverage_exposed": 0.61,
            "patience": 0.72,
        },
    )

    bad_guess = await client.post(
        "/api/verify-intel",
        json={
            "caller_id": caller_id,
            "submitted_text": "completely wrong guess that should fail",
        },
    )
    assert bad_guess.status_code == 200
    bad_payload = bad_guess.json()
    assert bad_payload["verified"] is False
    assert bad_payload["dossier"] is None

    status_before = await client.get(
        "/api/session-status",
        params={"caller_id": caller_id, "chapter_id": "the_broker"},
    )
    assert status_before.status_code == 200
    status_payload = status_before.json()
    assert status_payload["has_released_session"] is True
    assert status_payload["intel_released"] is True
    assert status_payload["intel_verified"] is False
    assert "session_intel_sentence" not in status_payload

    ok = await client.post(
        "/api/verify-intel",
        json={
            "caller_id": caller_id,
            "submitted_text": "the red ledger is buried under pier 9 at midnight",
        },
    )
    assert ok.status_code == 200
    payload = ok.json()
    assert payload["verified"] is True
    assert payload["similarity"] == 100.0
    assert payload["dossier"]["tactics_survived"] == ["CALIBRATED_QUESTION"]

    status_after = await client.get(
        "/api/session-status",
        params={"caller_id": caller_id, "chapter_id": "the_broker"},
    )
    assert status_after.json()["intel_verified"] is True

    empty_status = await client.get(
        "/api/session-status",
        params={"caller_id": "nobody", "chapter_id": "the_broker"},
    )
    assert empty_status.status_code == 200
    assert empty_status.json()["has_released_session"] is False

    missing = await client.post(
        "/api/verify-intel",
        json={"caller_id": "nobody", "submitted_text": "anything"},
    )
    assert missing.status_code == 404

    # A newer non-released call locks out the previous win on both endpoints.
    await app.state.container.session_repo.create_session(
        call_sid="CA-NEWER-LOSS",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="MEDIUM",
        session_intel_sentence="The wire traces back to a shell company in Zurich.",
    )
    await app.state.container.session_repo.finalize_session(
        "CA-NEWER-LOSS",
        call_status="LOST_PATIENCE",
        final_state={"compliance": 0.2},
        duration_sec=30,
        intel_released=False,
    )
    locked_status = await client.get(
        "/api/session-status",
        params={"caller_id": caller_id, "chapter_id": "the_broker"},
    )
    assert locked_status.status_code == 200
    assert locked_status.json()["has_released_session"] is False

    stale_verify = await client.post(
        "/api/verify-intel",
        json={
            "caller_id": caller_id,
            "chapter_id": "the_broker",
            "submitted_text": "The red ledger is buried under Pier Nine at midnight.",
        },
    )
    assert stale_verify.status_code == 404


async def test_production_signature_gate(tmp_path) -> None:
    token = "test-auth-token"
    settings = make_settings(
        tmp_path,
        environment="production",
        public_host="example.com",
        twilio_auth_token=token,
    )
    validator = RequestValidator(token)

    async with running_app(settings) as (_, client):
        missing = await client.post("/twiml", data={"CallSid": "CA-SIG"})
        assert missing.status_code == 403

        params = {"CallSid": "CA-SIG", "From": "+14155550199"}
        signature = validator.compute_signature("https://example.com/twiml", params)
        signed = await client.post(
            "/twiml",
            data=params,
            headers={"X-Twilio-Signature": signature},
        )
        assert signed.status_code == 200
        assert "<ConversationRelay" in signed.text

        bad = await client.post(
            "/twilio/usage-trigger",
            data={"TriggerValue": "18.00"},
            headers={"X-Twilio-Signature": "forged"},
        )
        assert bad.status_code == 403
