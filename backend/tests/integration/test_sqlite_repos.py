"""T1-MEM-01 + WAL persistence, chapter isolation, UTC reset, and adapter checks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.bootstrap.config import Settings
from app.domain.models.evaluation import CallerTone, MoveType
from app.infrastructure.chapters.json_catalog import JsonChapterCatalog
from app.infrastructure.llm.litellm_gateway import (
    EvaluatorParseError,
    LiteLLMGateway,
    extract_json_object,
    parse_evaluator_output,
)
from app.infrastructure.persistence.sqlite.database import Database
from app.infrastructure.persistence.sqlite.repositories import (
    SQLiteFinOpsRepo,
    SQLiteFlagRepo,
    SQLiteMemoryRepo,
    SQLiteSessionRepo,
    utc_today,
)


async def test_wal_mode_enabled(sqlite_db: Database) -> None:
    row = await sqlite_db.fetchone("PRAGMA journal_mode")
    assert row is not None
    assert row[0].lower() == "wal"


async def test_finops_daily_seconds_accumulate_and_reset_utc(
    sqlite_db: Database,
) -> None:
    finops = SQLiteFinOpsRepo(sqlite_db)
    caller_id = "+14155550199"
    assert await finops.get_daily_seconds_used(caller_id) == 0
    assert await finops.add_daily_seconds(caller_id, 120) == 120
    assert await finops.add_daily_seconds(caller_id, 60) == 180

    stale = (datetime.now(UTC).date() - timedelta(days=1)).isoformat()
    await sqlite_db.execute(
        "UPDATE caller_finops SET last_call_date = ? WHERE caller_id = ?",
        (stale, caller_id),
    )
    await sqlite_db.commit()

    assert await finops.get_daily_seconds_used(caller_id) == 0
    assert await finops.add_daily_seconds(caller_id, 30) == 30


async def test_chapter_memory_is_isolated_per_chapter(
    sqlite_db: Database,
) -> None:
    memory = SQLiteMemoryRepo(sqlite_db)
    caller_id = "browser-multi-chapter"

    await memory.update_caller_memory(
        caller_id,
        "the_broker",
        outcome="LOST_SUSPICION",
        difficulty="HARD",
        aliases=["Marcus", "Ghost"],
        weaknesses=["claimed_solo_operator"],
    )
    updated = await memory.update_caller_memory(
        caller_id,
        "the_broker",
        aliases=["Marcus", "Sarah"],
        weaknesses=["claimed_solo_operator", "name_marcus"],
    )
    other = await memory.get_caller_memory(caller_id, "chapter_two")

    assert updated.last_outcome == "LOST_SUSPICION"
    assert updated.claimed_aliases == ["Marcus", "Ghost", "Sarah"]
    assert updated.exposed_weaknesses == ["claimed_solo_operator", "name_marcus"]

    assert other.last_outcome == "NONE"
    assert other.claimed_aliases == []
    assert other.exposed_weaknesses == []


async def test_session_repo_roundtrip_and_single_duration_count(
    sqlite_db: Database,
) -> None:
    finops = SQLiteFinOpsRepo(sqlite_db)
    memory = SQLiteMemoryRepo(sqlite_db)
    sessions = SQLiteSessionRepo(sqlite_db, finops_repo=finops, memory_repo=memory)

    caller_id = "browser-session"
    created = await sessions.create_session(
        call_sid="CA-1",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="EASY",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )
    assert created.call_status == "ACTIVE"
    assert created.chapter_id == "the_broker"

    await sessions.set_intel_released("CA-1", True)
    latest = await sessions.get_latest_released_session(caller_id, "the_broker")
    assert latest is not None and latest.call_sid == "CA-1"

    await sessions.mark_intel_verified("CA-1")
    await sessions.finalize_session(
        "CA-1",
        call_status="WON",
        final_state={"compliance": 0.90},
        duration_sec=90,
        intel_released=True,
    )
    assert await finops.get_daily_seconds_used(caller_id) == 90

    # Higher duration only adds the delta; lower duration does not subtract.
    await sessions.record_call_duration("CA-1", 120)
    await sessions.record_call_duration("CA-1", 60)
    assert await finops.get_daily_seconds_used(caller_id) == 120


async def test_kill_switch_persists_across_reconnect(tmp_path) -> None:
    path = tmp_path / "persist.db"
    db1 = Database(path)
    await db1.connect()
    flags1 = SQLiteFlagRepo(db1)
    assert await flags1.is_kill_switch_active() is False
    await flags1.set_kill_switch(True)
    await db1.close()

    db2 = Database(path)
    await db2.connect()
    try:
        flags2 = SQLiteFlagRepo(db2)
        assert await flags2.is_kill_switch_active() is True
    finally:
        await db2.close()


def test_json_chapter_catalog_loads_broker_chapter() -> None:
    catalog = JsonChapterCatalog()
    broker = catalog.default_chapter()
    assert broker.chapter_id == "the_broker"
    assert len(broker.artifacts) >= 20
    assert utc_today()


def test_settings_contract() -> None:
    settings = Settings(_env_file=None, public_host="https://example.com/")
    assert settings.public_host == "example.com"
    assert settings.base_url == "https://example.com"
    assert settings.relay_ws_url == "wss://example.com/ws/relay"
    assert settings.enforce_signatures is False


def test_litellm_json_extraction_and_validation() -> None:
    valid = (
        '{"primary_move": "LEVERAGE_PLAY", "caller_tone": "CONFIDENT", '
        '"conflict_kind": "none", "conflict_severity": 0.0, '
        '"signals": {"move_strength": 0.85, "credibility": 0.8}, '
        '"memory_updates": [{"kind": "term", "key": "offer_amount", "value": "$50k"}], '
        '"evaluation_failed": true}'
    )
    assert extract_json_object(f"```json\n{valid}\n```")["primary_move"] == "LEVERAGE_PLAY"
    parsed = parse_evaluator_output(valid)
    assert parsed.primary_move is MoveType.LEVERAGE_PLAY
    assert parsed.caller_tone is CallerTone.CONFIDENT
    assert parsed.evaluation_failed is False
    with pytest.raises(EvaluatorParseError):
        extract_json_object("not json")


async def test_litellm_gateway_streaming_and_safe_fallback(monkeypatch) -> None:
    captured_kwargs: list[dict] = []

    async def fake_acompletion(**kwargs):
        captured_kwargs.append(kwargs)
        if kwargs.get("stream"):
            async def chunks():
                for token in ("Fifty ", "", "grand?"):
                    yield SimpleNamespace(
                        choices=[SimpleNamespace(delta=SimpleNamespace(content=token))]
                    )

            return chunks()
        raise RuntimeError("provider down")

    monkeypatch.setattr(
        "app.infrastructure.llm.litellm_gateway.litellm.acompletion",
        fake_acompletion,
    )
    gw = LiteLLMGateway(fast_model="gemini/gemini-2.5-flash", eval_model="gemini/gemini-2.5-flash")
    tokens = [t async for t in gw.stream_reply([{"role": "user", "content": "hi"}])]
    assert tokens == ["Fifty ", "grand?"]
    assert captured_kwargs[0]["reasoning_effort"] == "none"
    assert captured_kwargs[0]["max_tokens"] == 100

    eval_out = await gw.evaluate_turn([{"role": "user", "content": "hi"}])
    assert captured_kwargs[1]["reasoning_effort"] == "none"
    assert captured_kwargs[1]["max_tokens"] == 350
    assert eval_out.primary_move is MoveType.HEDGING_OR_STALL
    assert eval_out.caller_tone is CallerTone.CALM
    assert eval_out.evaluation_failed is True


async def test_concurrent_finalize_and_duration_webhook_bill_once(
    sqlite_db: Database,
) -> None:
    import asyncio

    finops = SQLiteFinOpsRepo(sqlite_db)
    memory = SQLiteMemoryRepo(sqlite_db)
    sessions = SQLiteSessionRepo(sqlite_db, finops_repo=finops, memory_repo=memory)

    caller_id = "browser-race-bill"
    await sessions.create_session(
        call_sid="CA-BILL-RACE",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="MEDIUM",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )

    await asyncio.gather(
        sessions.finalize_session(
            "CA-BILL-RACE",
            call_status="LOST_PATIENCE",
            duration_sec=100,
        ),
        sessions.record_call_duration("CA-BILL-RACE", 100),
    )

    assert await finops.get_daily_seconds_used(caller_id) == 100


async def test_duration_billing_rolls_back_when_finops_write_fails(
    sqlite_db: Database,
    monkeypatch,
) -> None:
    finops = SQLiteFinOpsRepo(sqlite_db)
    memory = SQLiteMemoryRepo(sqlite_db)
    sessions = SQLiteSessionRepo(sqlite_db, finops_repo=finops, memory_repo=memory)

    caller_id = "browser-rollback"
    await sessions.create_session(
        call_sid="CA-ROLLBACK",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="MEDIUM",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )

    async def boom(cid: str, seconds: int) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(finops, "_add_daily_seconds_tx", boom)
    with pytest.raises(RuntimeError, match="disk full"):
        await sessions.record_call_duration("CA-ROLLBACK", 120)

    row = await sessions.get_session("CA-ROLLBACK")
    assert row is not None and row.duration_sec == 0
    assert await finops.get_daily_seconds_used(caller_id) == 0


async def test_concurrent_write_is_isolated_from_failing_transaction(
    sqlite_db: Database,
    monkeypatch,
) -> None:
    import asyncio

    finops = SQLiteFinOpsRepo(sqlite_db)
    memory = SQLiteMemoryRepo(sqlite_db)
    flags = SQLiteFlagRepo(sqlite_db)
    sessions = SQLiteSessionRepo(sqlite_db, finops_repo=finops, memory_repo=memory)

    caller_id = "browser-iso"
    await sessions.create_session(
        call_sid="CA-ISO",
        caller_id=caller_id,
        chapter_id="the_broker",
        client_type="browser_sdk",
        difficulty="MEDIUM",
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )

    entered = asyncio.Event()
    release = asyncio.Event()

    async def pause_then_fail(cid: str, seconds: int) -> None:
        entered.set()
        await release.wait()
        raise RuntimeError("boom")

    monkeypatch.setattr(finops, "_add_daily_seconds_tx", pause_then_fail)
    failing_task = asyncio.create_task(sessions.record_call_duration("CA-ISO", 120))
    await entered.wait()

    sibling_task = asyncio.create_task(flags.set_kill_switch(True))
    read_task = asyncio.create_task(sessions.get_session("CA-ISO"))
    await asyncio.sleep(0.02)
    release.set()

    with pytest.raises(RuntimeError, match="boom"):
        await failing_task
    await sibling_task
    concurrent_read = await read_task

    assert concurrent_read is not None and concurrent_read.duration_sec == 0
    row = await sessions.get_session("CA-ISO")
    assert row is not None and row.duration_sec == 0
    assert await flags.is_kill_switch_active() is True
