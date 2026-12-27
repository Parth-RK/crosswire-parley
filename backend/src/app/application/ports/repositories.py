"""Persistence port protocols and domain-neutral session record."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from app.domain.models.state import ReturningCallerContext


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
    ) -> CallSessionRecord: ...

    async def get_session(self, call_sid: str) -> CallSessionRecord | None: ...

    async def get_latest_released_session(
        self, caller_id: str, chapter_id: str | None = None
    ) -> CallSessionRecord | None: ...

    async def set_intel_released(
        self, call_sid: str, released: bool = True
    ) -> None: ...

    async def mark_intel_verified(self, call_sid: str) -> None: ...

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
