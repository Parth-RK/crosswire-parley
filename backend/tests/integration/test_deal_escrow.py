"""Integration tests for POST /api/deal/stage-escrow security and idempotency."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.application.services.call_session import CallSession
from app.bootstrap.config import Settings
from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import ClientType, Difficulty
from app.domain.services.psych_engine import new_state
from app.main import create_app


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        sqlite_path=str(tmp_path / "deal.db"),
        chapters_dir=str(Path(__file__).resolve().parents[3] / "chapters"),
        enforce_signatures=False,
        ui_token_secret="test-ui-secret-for-deal-endpoint",
        twilio_account_sid="AC00000000000000000000000000000000",
        twilio_api_key_sid="SK00000000000000000000000000000000",
        twilio_api_key_secret="secret",
        twilio_twiml_app_sid="AP00000000000000000000000000000000",
    )


def test_stage_escrow_auth_budget_and_idempotency(
    tmp_path: Path, broker_profile: ChapterProfile
) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        container = app.state.container
        caller_id = "browser-escrow-1"
        ui_token = container.ui_token_signer.issue(caller_id)[0]
        state = new_state(
            call_sid="CA-ESCROW-1",
            caller_id=caller_id,
            chapter=broker_profile,
            difficulty=Difficulty.MEDIUM,
            session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
        ).model_copy(
            update={
                "committed_offer_usd": 340_000,
                "required_earnest_usd": 120_000,
                "settlement_status": "TERMS_AGREED",
            }
        )
        async def _seed_session() -> None:
            session = CallSession(
                session_id="VX-ESCROW-1",
                chapter=broker_profile,
                state=state,
                client_type=ClientType.BROWSER_SDK,
            )
            await container.registry.register(session)

        assert client.portal is not None
        client.portal.call(_seed_session)

        # Bad Idempotency-Key -> 400
        res_bad_key = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "short"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": ui_token,
                "amount_usd": 120_000,
            },
        )
        assert res_bad_key.status_code == 400

        # Invalid token -> 401
        res_bad_tok = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "idem-key-0001"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": "forged",
                "amount_usd": 120_000,
            },
        )
        assert res_bad_tok.status_code == 401

        # Over budget -> 400
        res_over = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "idem-key-0002"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": ui_token,
                "amount_usd": 900_000,
            },
        )
        assert res_over.status_code == 400

        # Partial hold -> SHORTFALL, pin masked
        res_partial = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "idem-key-0003"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": ui_token,
                "amount_usd": 50_000,
            },
        )
        assert res_partial.status_code == 200
        body_partial = res_partial.json()
        assert body_partial["settlement_status"] == "SHORTFALL"
        assert body_partial["escrow_pin"] is None
        assert body_partial["escrow_staged_usd"] == 50_000

        # Replay same idempotency key -> no double-debit, PIN still masked
        res_replay = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "idem-key-0003"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": ui_token,
                "amount_usd": 50_000,
            },
        )
        assert res_replay.status_code == 200
        assert res_replay.json()["escrow_staged_usd"] == 50_000
        assert res_replay.json()["escrow_pin"] is None

        # Top up remaining earnest -> ESCROW_STAGED with 4-digit PIN
        res_ok = client.post(
            "/api/deal/stage-escrow",
            headers={"Idempotency-Key": "idem-key-0004"},
            json={
                "call_sid": "CA-ESCROW-1",
                "caller_id": caller_id,
                "ui_token": ui_token,
                "amount_usd": 70_000,
            },
        )
        assert res_ok.status_code == 200
        body = res_ok.json()
        assert body["settlement_status"] == "ESCROW_STAGED"
        assert body["escrow_staged_usd"] == 120_000
        assert body["escrow_ref_short"].startswith("UETR-")
        assert len(body["escrow_pin"]) == 4 and body["escrow_pin"].isdigit()
