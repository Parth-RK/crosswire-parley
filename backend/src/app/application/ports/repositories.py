"""Persistence port protocols and domain-neutral session record."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from app.domain.models.state import RelationshipStage, ReturningCallerContext


@dataclass(slots=True)
class CallerRelationshipRecord:
    """Chapter-wide NPC relationship and identity memory record."""

    caller_id: str
    chapter_id: str
    known_name: str | None = None
    claimed_aliases: tuple[str, ...] = ()
    relationship_score: float = 0.20
    relationship_stage: RelationshipStage = RelationshipStage.STRANGER
    total_calls: int = 0
    wins: int = 0
    consecutive_suspicion_losses: int = 0
    last_outcome: str = "NONE"
    last_call_sid: str | None = None
    last_story_id: str | None = None
    last_call_ended_at: str | None = None
    last_verdict_code: str | None = None
    last_intel_verified: bool = False


@dataclass(slots=True)
class CallSessionRecord:
    """Persisted session row decoupled from SQLite drivers."""

    call_sid: str
    caller_id: str
    chapter_id: str
    client_type: str
    difficulty: str
    session_intel_sentence: str
    intel_released: bool = False
    intel_verified: bool = False
    call_status: str = "ACTIVE"
    final_state_json: str = "{}"
    duration_sec: int = 0
    created_at: str = ""
    ended_at: str | None = None

    @property
    def final_state(self) -> dict[str, Any]:
        try:
            parsed = json.loads(self.final_state_json)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}


class FinOpsRepo(Protocol):
    async def get_daily_seconds_used(self, caller_id: str) -> int: ...

    async def add_daily_seconds(self, caller_id: str, seconds: int) -> int: ...

    async def copy_daily_seconds(
        self, from_caller_id: str, to_caller_id: str
    ) -> int: ...


class RelationshipRepo(Protocol):
    async def get_relationship(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord: ...

    async def record_call_start(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord: ...

    async def update_relationship(
        self,
        caller_id: str,
        chapter_id: str,
        *,
        outcome: str | None = None,
        known_name: str | None = None,
        aliases: Iterable[str] = (),
        score_delta: float = 0.0,
        last_call_sid: str | None = None,
        last_story_id: str | None = None,
        last_call_ended_at: str | None = None,
        clear_verdict: bool = False,
        last_verdict_code: str | None = None,
        last_intel_verified: bool | None = None,
    ) -> CallerRelationshipRecord: ...


class MemoryRepo(Protocol):
    async def get_caller_memory(
        self, caller_id: str, chapter_id: str
    ) -> ReturningCallerContext: ...

    async def record_call_start(
        self, caller_id: str, chapter_id: str, difficulty: str
    ) -> ReturningCallerContext: ...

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
    ) -> ReturningCallerContext: ...


class SessionRepo(Protocol):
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
    ) -> CallSessionRecord: ...

    async def get_session(self, call_sid: str) -> CallSessionRecord | None: ...

    async def get_latest_released_session(
        self, caller_id: str, chapter_id: str | None = None
    ) -> CallSessionRecord | None: ...

    async def set_intel_released(
        self, call_sid: str, released: bool = True
    ) -> None: ...

    async def mark_intel_verified(
        self,
        call_sid: str,
        *,
        verdict_code: str | None = None,
        award_bonus: bool = True,
    ) -> bool: ...

    async def record_call_duration(self, call_sid: str, duration_sec: int) -> int: ...

    async def finalize_session(
        self,
        call_sid: str,
        *,
        call_status: str,
        final_state: dict[str, Any] | str | None = None,
        duration_sec: int = 0,
        intel_released: bool | None = None,
        intel_verified: bool | None = None,
    ) -> None: ...


class FlagRepo(Protocol):
    async def get_flag(
        self, flag_key: str, default: str | None = None
    ) -> str | None: ...

    async def set_flag(self, flag_key: str, flag_value: str) -> None: ...

    async def is_kill_switch_active(self) -> bool: ...

    async def set_kill_switch(self, active: bool) -> None: ...


class CustomStoryRepo(Protocol):
    async def save_custom_story(
        self,
        *,
        story_id: str,
        caller_id: str,
        chapter_id: str,
        story_json: str,
        expires_at: str,
    ) -> None: ...

    async def get_custom_story(
        self, story_id: str, caller_id: str
    ) -> str | None: ...


@dataclass(slots=True)
class DealSettlementRecord:
    """Idempotent authenticated escrow hold row."""

    call_sid: str
    caller_id: str
    idempotency_key: str
    amount_usd: int
    rail: str
    escrow_ref: str
    status: str


class DealSettlementRepo(Protocol):
    async def get_by_idempotency_key(
        self, call_sid: str, idempotency_key: str
    ) -> DealSettlementRecord | None: ...

    async def record_settlement(self, record: DealSettlementRecord) -> None: ...
