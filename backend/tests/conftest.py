"""Shared Tier-1 fixtures: broker profile, pure-memory fakes, and optional SQLite db."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterable
from pathlib import Path
from typing import Any

import pytest

from app.application.ports.chapters import ChapterNotFoundError
from app.application.ports.repositories import CallSessionRecord
from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import (
    CallerTone,
    EvaluatorOutput,
    MemoryKind,
    MemoryUpdate,
    MoveType,
    SituationalSignals,
)
from app.domain.models.state import ReturningCallerContext

REPO_ROOT = Path(__file__).resolve().parents[2]
BROKER_JSON = REPO_ROOT / "chapters" / "the_broker.json"


@pytest.fixture(scope="session")
def broker_profile() -> ChapterProfile:
    return ChapterProfile.model_validate_json(BROKER_JSON.read_text(encoding="utf-8"))


class InMemoryChapterCatalog:
    def __init__(self, chapters: list[ChapterProfile]) -> None:
        self._by_id = {ch.chapter_id: ch for ch in chapters}
        self._default = chapters[0]

    def get(self, chapter_id: str) -> ChapterProfile:
        if chapter_id not in self._by_id:
            raise ChapterNotFoundError(chapter_id)
        return self._by_id[chapter_id]

    def list_all(self) -> list[ChapterProfile]:
        return list(self._by_id.values())

    def default_chapter(self) -> ChapterProfile:
        return self._default


class FakeLLMGateway:
    """Deterministic stand-in for LLMGateway."""

    def __init__(
        self,
        tokens: tuple[str, ...] = ("Fifty grand? ", "Prove it."),
        evaluation: EvaluatorOutput | None = None,
    ) -> None:
        self.tokens = tokens
        self.evaluation = evaluation or EvaluatorOutput(
            primary_move=MoveType.OFFER_OR_CONCESSION,
            caller_tone=CallerTone.CONFIDENT,
            signals=SituationalSignals(move_strength=0.75, credibility=0.75),
            memory_updates=[
                MemoryUpdate(
                    kind=MemoryKind.TERM, key="payment_method", value="wire"
                )
            ],
        )

    async def stream_reply(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        for token in self.tokens:
            yield token

    async def evaluate_turn(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> EvaluatorOutput:
        return self.evaluation

    async def generate_story(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 950,
    ) -> dict[str, Any]:
        return {
            "title": "Tokyo Patent Leak",
            "brief": {
                "case_code": "FILE 22 // TOKYO PATENT",
                "hook": "A clinical trial dataset vanished before the morning filing in Shibuya.",
                "player_role": "IP counsel hired to keep the patent alive quietly.",
                "situation": "The patent board meets at 09:00 and someone walked out with the master synthesis notes.",
                "objective": "Get The Broker to speak the surviving drop clue before line two buys it.",
                "rival_threat": "A rival pharma syndicate wants the synthesis notes erased.",
                "cover_angles": [
                  {"label": "Outbid", "hint": "Beat the syndicate with cleared wire terms."},
                  {"label": "Exposure", "hint": "Point out regulators freeze the whole filing at dawn."},
                  {"label": "Discretion", "hint": "Keep the handoff quiet and clean."},
                ],
                "npc_context": "You hold one verified lead on the stolen Shibuya biotech filing. Line two represents a rival bidder.",
                "domain_scope": "Biotech IP theft in Tokyo. Ignore unrelated street crimes.",
            },
            "tier_overlays": {
                "EASY": {
                    "tier_label": "Layer 01 — The Lab",
                    "tier_stakes": "Courier window closes before Shinjuku traffic clears.",
                    "opening_line": "Three minutes before line two buys the Tokyo filing. What's your angle?",
                },
                "MEDIUM": {
                    "tier_label": "Layer 02 — The Vault",
                    "tier_stakes": "Legal counsel already flagged the breach internally.",
                    "opening_line": "Four minutes before Tokyo clears this file to line two. Why sell to you?",
                },
                "HARD": {
                    "tier_label": "Layer 03 — The Proxy",
                    "tier_stakes": "Offshore lawyers are already drafting the injunction.",
                    "opening_line": "Five minutes until the proxy clears. Give me one solid reason to stay on.",
                },
                "HELL": {
                    "tier_label": "Layer 04 — The Board",
                    "tier_stakes": "Both sides have monitors on the switchboard.",
                    "opening_line": "Seven minutes before the board buries the trial data forever. Impress me.",
                },
            },
            "loss_fallout": {
                "LOST_SOLD_TO_RIVAL": "Line two cleared the buyout before Shinjuku woke up. The trial patent died in committee.",
                "LOST_SUSPICION": "The Broker dumped the Tokyo SIM and tipped off the rival syndicate.",
                "LOST_PATIENCE": "You stalled past the lab courier window and lost the filing.",
            },
            "lead": {
                "sentence": "The lab backup drive is taped under Locker Seven at Shibuya Station.",
                "verdict_code": "RECOVERY // SHIBUYA 07",
                "epilogue": "Counsel recovers the synthesis backup before the board convenes, blocking the rival filing cold.",
                "consequence_stamp": "PATENT FILING PROTECTED",
                "next_hook": "Someone with badge access still pulled the original drive.",
            },
        }


class SlowStreamLLMGateway(FakeLLMGateway):
    """Streams one clause, then blocks so tests can barge in mid-sentence."""

    def __init__(self) -> None:
        super().__init__(tokens=())
        self.first_chunk_sent = asyncio.Event()

    async def stream_reply(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 60,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        yield "You probably think "
        self.first_chunk_sent.set()
        await asyncio.sleep(30)
        yield "I'm bluffing about the other buyer."


class InMemoryRelaySink:
    """Captures outbound RelaySink frames without WebSockets."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.closed = False
        self.first_text = asyncio.Event()

    async def send_text(
        self,
        token: str,
        *,
        last: bool,
        lang: str | None = None,
        interruptible: bool = True,
        preemptible: bool = True,
    ) -> None:
        frame: dict[str, Any] = {
            "type": "text",
            "token": token,
            "last": last,
            "interruptible": interruptible,
            "preemptible": preemptible,
        }
        if lang is not None:
            frame["lang"] = lang
        self.sent.append(frame)
        self.first_text.set()

    async def end_call(self, handoff_data: dict[str, Any]) -> None:
        self.sent.append({"type": "end", "handoffData": handoff_data})

    async def close(self) -> None:
        self.closed = True


class InMemoryUIEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    async def broadcast(self, caller_id: str, payload: dict[str, Any]) -> None:
        self.events.append((caller_id, payload))


class InMemoryFinOpsRepo:
    def __init__(self) -> None:
        self.seconds_by_caller: dict[str, int] = {}

    async def get_daily_seconds_used(self, caller_id: str) -> int:
        return self.seconds_by_caller.get(caller_id, 0)

    async def add_daily_seconds(self, caller_id: str, seconds: int) -> int:
        total = self.seconds_by_caller.get(caller_id, 0) + seconds
        self.seconds_by_caller[caller_id] = total
        return total


class InMemoryFlagRepo:
    def __init__(self) -> None:
        self.flags: dict[str, str] = {"kill_switch_active": "false"}

    async def get_flag(self, flag_key: str, default: str | None = None) -> str | None:
        return self.flags.get(flag_key, default)

    async def set_flag(self, flag_key: str, flag_value: str) -> None:
        self.flags[flag_key] = flag_value

    async def is_kill_switch_active(self) -> bool:
        return self.flags.get("kill_switch_active", "false").lower() == "true"

    async def set_kill_switch(self, active: bool) -> None:
        self.flags["kill_switch_active"] = "true" if active else "false"


class InMemoryMemoryRepo:
    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], ReturningCallerContext] = {}

    async def get_caller_memory(
        self, caller_id: str, chapter_id: str
    ) -> ReturningCallerContext:
        return self._rows.setdefault(
            (caller_id, chapter_id),
            ReturningCallerContext(caller_id=caller_id, chapter_id=chapter_id),
        )

    async def record_call_start(
        self, caller_id: str, chapter_id: str, difficulty: str
    ) -> ReturningCallerContext:
        ctx = await self.get_caller_memory(caller_id, chapter_id)
        updated = ctx.model_copy(
            update={"total_attempts": ctx.total_attempts + 1}
        )
        self._rows[(caller_id, chapter_id)] = updated
        return updated

    async def update_caller_memory(
        self,
        caller_id: str,
        chapter_id: str,
        *,
        outcome: str | None = None,
        difficulty: str | None = None,
        aliases: Iterable[str] = (),
        weaknesses: Iterable[str] = (),
        last_call_sid: str | None = None,
        last_story_id: str | None = None,
        last_lead_id: str | None = None,
        last_verdict_code: str | None = None,
        clear_verdict: bool = False,
        last_intel_released: bool | None = None,
        last_intel_verified: bool | None = None,
        last_call_ended_at: str | None = None,
        increment_wins: bool = False,
    ) -> ReturningCallerContext:
        ctx = await self.get_caller_memory(caller_id, chapter_id)
        next_verified = False if clear_verdict else (
            ctx.last_intel_verified if last_intel_verified is None else last_intel_verified
        )
        next_verdict = None if clear_verdict else (
            last_verdict_code if last_verdict_code is not None and next_verified else ctx.last_verdict_code
        )
        updated = ctx.model_copy(
            update={
                "last_outcome": outcome or ctx.last_outcome,
                "claimed_aliases": list(dict.fromkeys([*ctx.claimed_aliases, *aliases])),
                "exposed_weaknesses": list(
                    dict.fromkeys([*ctx.exposed_weaknesses, *weaknesses])
                ),
                "wins": ctx.wins + (1 if increment_wins else 0),
                "last_call_sid": last_call_sid or ctx.last_call_sid,
                "last_story_id": last_story_id or ctx.last_story_id,
                "last_lead_id": last_lead_id or ctx.last_lead_id,
                "last_verdict_code": next_verdict,
                "last_intel_released": (
                    ctx.last_intel_released if last_intel_released is None else last_intel_released
                ),
                "last_intel_verified": next_verified,
                "last_call_ended_at": last_call_ended_at or ctx.last_call_ended_at,
            }
        )
        self._rows[(caller_id, chapter_id)] = updated
        return updated


class InMemorySessionRepo:
    def __init__(self) -> None:
        self._sessions: dict[str, CallSessionRecord] = {}

    async def create_session(
        self,
        *,
        call_sid: str,
        caller_id: str,
        chapter_id: str,
        client_type: str,
        difficulty: str,
        session_intel_sentence: str,
        memory_scope_key: str | None = None,
        record_attempt: bool = True,
    ) -> CallSessionRecord:
        record = CallSessionRecord(
            call_sid=call_sid,
            caller_id=caller_id,
            chapter_id=chapter_id,
            client_type=client_type,
            difficulty=difficulty,
            session_intel_sentence=session_intel_sentence,
        )
        self._sessions[call_sid] = record
        return record

    async def get_session(self, call_sid: str) -> CallSessionRecord | None:
        return self._sessions.get(call_sid)

    async def get_latest_released_session(
        self, caller_id: str, chapter_id: str | None = None
    ) -> CallSessionRecord | None:
        matches = [
            rec
            for rec in self._sessions.values()
            if rec.caller_id == caller_id
            and (chapter_id is None or rec.chapter_id == chapter_id)
        ]
        if not matches:
            return None
        latest = matches[-1]
        return latest if latest.intel_released else None

    async def set_intel_released(self, call_sid: str, released: bool = True) -> None:
        if call_sid in self._sessions:
            self._sessions[call_sid].intel_released = released

    async def mark_intel_verified(
        self,
        call_sid: str,
        *,
        verdict_code: str | None = None,
        award_bonus: bool = True,
    ) -> bool:
        rec = self._sessions.get(call_sid)
        if rec is None or rec.intel_verified:
            return False
        rec.intel_verified = True
        return True

    async def record_call_duration(self, call_sid: str, duration_sec: int) -> int:
        return 0

    async def finalize_session(
        self,
        call_sid: str,
        *,
        call_status: str,
        final_state: dict[str, Any] | str | None = None,
        duration_sec: int = 0,
        intel_released: bool | None = None,
        intel_verified: bool | None = None,
    ) -> None:
        rec = self._sessions.get(call_sid)
        if rec is None:
            return
        rec.call_status = call_status
        rec.duration_sec = max(rec.duration_sec, duration_sec)
        if intel_released is not None:
            rec.intel_released = intel_released
        if intel_verified is not None:
            rec.intel_verified = intel_verified


@pytest.fixture
def chapter_catalog(broker_profile: ChapterProfile) -> InMemoryChapterCatalog:
    return InMemoryChapterCatalog([broker_profile])


@pytest.fixture
async def sqlite_db(tmp_path):
    from app.infrastructure.persistence.sqlite.database import Database

    database = Database(tmp_path / "broker-test.db")
    await database.connect()
    try:
        yield database
    finally:
        await database.close()
