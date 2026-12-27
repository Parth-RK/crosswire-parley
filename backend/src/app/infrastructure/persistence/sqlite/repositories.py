"""Concrete SQLite implementations of FinOpsRepo, MemoryRepo, SessionRepo, FlagRepo."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from app.application.ports.repositories import CallSessionRecord
from app.domain.models.state import Difficulty, ReturningCallerContext
from app.infrastructure.persistence.sqlite.database import Database

VALID_OUTCOMES = (
    "NONE",
    "WON",
    "LOST_SUSPICION",
    "LOST_PATIENCE",
    "LOST_SOLD_TO_RIVAL",
)
VALID_DIFFICULTIES = ("EASY", "MEDIUM", "HARD", "HELL")
VALID_CLIENT_TYPES = ("browser_sdk", "us_pstn")


def utc_today() -> str:
    """Return the current UTC date as ``YYYY-MM-DD`` (daily-cap window)."""
    return datetime.now(UTC).date().isoformat()


def _load_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if str(item)]


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = str(item).strip()
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


class SQLiteFinOpsRepo:
    """Cross-chapter per-caller UTC daily seconds tracker."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def _ensure_today_tx(self, caller_id: str) -> int:
        today = utc_today()
        await self._db.execute(
            "INSERT OR IGNORE INTO caller_finops (caller_id, last_call_date) VALUES (?, ?)",
            (caller_id, today),
        )
        await self._db.execute(
            """
            UPDATE caller_finops
               SET daily_seconds_used = 0,
                   last_call_date = ?,
                   updated_at = datetime('now')
             WHERE caller_id = ? AND last_call_date != ?
            """,
            (today, caller_id, today),
        )
        row = await self._db.fetchone(
            "SELECT daily_seconds_used FROM caller_finops WHERE caller_id = ?",
            (caller_id,),
        )
        return int(row["daily_seconds_used"]) if row else 0

    async def get_daily_seconds_used(self, caller_id: str) -> int:
        async with self._db.transaction():
            return await self._ensure_today_tx(caller_id)

    async def _add_daily_seconds_tx(self, caller_id: str, seconds: int) -> None:
        """Update caller_finops inside the caller's open SQLite transaction."""
        today = utc_today()
        await self._ensure_today_tx(caller_id)
        await self._db.execute(
            """
            UPDATE caller_finops
               SET daily_seconds_used = CASE
                       WHEN last_call_date = ? THEN daily_seconds_used + ?
                       ELSE ?
                   END,
                   last_call_date = ?,
                   updated_at = datetime('now')
             WHERE caller_id = ?
            """,
            (today, int(seconds), int(seconds), today, caller_id),
        )

    async def add_daily_seconds(self, caller_id: str, seconds: int) -> int:
        if seconds < 0:
            raise ValueError("seconds must be non-negative")
        async with self._db.transaction():
            await self._add_daily_seconds_tx(caller_id, seconds)
            row = await self._db.fetchone(
                "SELECT daily_seconds_used FROM caller_finops WHERE caller_id = ?",
                (caller_id,),
            )
            return int(row["daily_seconds_used"]) if row else int(seconds)


class SQLiteMemoryRepo:
    """Chapter-isolated returning-caller memory repository."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def _ensure_row_tx(self, caller_id: str, chapter_id: str) -> None:
        await self._db.execute(
            """
            INSERT OR IGNORE INTO caller_chapter_memory (caller_id, chapter_id)
            VALUES (?, ?)
            """,
            (caller_id, chapter_id),
        )

    async def _get_caller_memory_tx(
        self, caller_id: str, chapter_id: str
    ) -> ReturningCallerContext:
        await self._ensure_row_tx(caller_id, chapter_id)
        row = await self._db.fetchone(
            """
            SELECT * FROM caller_chapter_memory
             WHERE caller_id = ? AND chapter_id = ?
            """,
            (caller_id, chapter_id),
        )
        assert row is not None
        return ReturningCallerContext(
            caller_id=row["caller_id"],
            chapter_id=row["chapter_id"],
            last_outcome=row["last_outcome"] or "NONE",
            last_difficulty=Difficulty(row["last_difficulty"] or "MEDIUM"),
            claimed_aliases=_load_json_list(row["claimed_aliases"]),
            exposed_weaknesses=_load_json_list(row["exposed_weaknesses"]),
            total_attempts=int(row["total_attempts"] or 0),
        )

    async def get_caller_memory(
        self, caller_id: str, chapter_id: str
    ) -> ReturningCallerContext:
        async with self._db.transaction():
            return await self._get_caller_memory_tx(caller_id, chapter_id)

    async def _record_call_start_tx(
        self, caller_id: str, chapter_id: str, difficulty: str
    ) -> ReturningCallerContext:
        if difficulty not in VALID_DIFFICULTIES:
            raise ValueError(f"invalid difficulty: {difficulty!r}")
        await self._ensure_row_tx(caller_id, chapter_id)
        await self._db.execute(
            """
            UPDATE caller_chapter_memory
               SET total_attempts = total_attempts + 1,
                   last_difficulty = ?,
                   updated_at = datetime('now')
             WHERE caller_id = ? AND chapter_id = ?
            """,
            (difficulty, caller_id, chapter_id),
        )
        return await self._get_caller_memory_tx(caller_id, chapter_id)

    async def record_call_start(
        self, caller_id: str, chapter_id: str, difficulty: str
    ) -> ReturningCallerContext:
        async with self._db.transaction():
            return await self._record_call_start_tx(caller_id, chapter_id, difficulty)

    async def update_caller_memory(
        self,
        caller_id: str,
        chapter_id: str,
        *,
        outcome: str | None = None,
        difficulty: str | None = None,
        aliases: Iterable[str] = (),
        weaknesses: Iterable[str] = (),
    ) -> ReturningCallerContext:
        if outcome is not None and outcome not in VALID_OUTCOMES:
            raise ValueError(f"invalid outcome: {outcome!r}")
        if difficulty is not None and difficulty not in VALID_DIFFICULTIES:
            raise ValueError(f"invalid difficulty: {difficulty!r}")

        async with self._db.transaction():
            current = await self._get_caller_memory_tx(caller_id, chapter_id)
            merged_aliases = _dedupe([*current.claimed_aliases, *aliases])
            merged_weaknesses = _dedupe([*current.exposed_weaknesses, *weaknesses])

            await self._db.execute(
                """
                UPDATE caller_chapter_memory
                   SET last_outcome = ?,
                       last_difficulty = ?,
                       claimed_aliases = ?,
                       exposed_weaknesses = ?,
                       updated_at = datetime('now')
                 WHERE caller_id = ? AND chapter_id = ?
                """,
                (
                    outcome or current.last_outcome,
                    difficulty or current.last_difficulty.value,
                    json.dumps(merged_aliases),
                    json.dumps(merged_weaknesses),
                    caller_id,
                    chapter_id,
                ),
            )
            return await self._get_caller_memory_tx(caller_id, chapter_id)


class SQLiteSessionRepo:
    """Session audit log and artifact release state."""

    def __init__(
        self,
        db: Database,
        *,
        finops_repo: SQLiteFinOpsRepo | None = None,
        memory_repo: SQLiteMemoryRepo | None = None,
    ) -> None:
        self._db = db
        self._finops = finops_repo or SQLiteFinOpsRepo(db)
        self._memory = memory_repo or SQLiteMemoryRepo(db)

    @staticmethod
    def _row_to_record(row: Any) -> CallSessionRecord:
        return CallSessionRecord(
            call_sid=row["call_sid"],
            caller_id=row["caller_id"],
            chapter_id=row["chapter_id"] or "the_broker",
            client_type=row["client_type"],
            difficulty=row["difficulty"],
            session_intel_sentence=row["session_intel_sentence"],
            intel_released=bool(row["intel_released"]),
            intel_verified=bool(row["intel_verified"]),
            call_status=row["call_status"],
            final_state_json=row["final_state_json"] or "{}",
            duration_sec=int(row["duration_sec"] or 0),
            created_at=row["created_at"] or "",
            ended_at=row["ended_at"],
        )

    async def create_session(
        self,
        *,
        call_sid: str,
        caller_id: str,
        chapter_id: str,
        client_type: str,
        difficulty: str,
        session_intel_sentence: str,
    ) -> CallSessionRecord:
        if client_type not in VALID_CLIENT_TYPES:
            raise ValueError(f"invalid client_type: {client_type!r}")
        if difficulty not in VALID_DIFFICULTIES:
            raise ValueError(f"invalid difficulty: {difficulty!r}")

        async with self._db.transaction():
            await self._memory._record_call_start_tx(caller_id, chapter_id, difficulty)
            await self._db.execute(
                """
                INSERT INTO call_sessions (
                    call_sid, caller_id, chapter_id, client_type, difficulty, session_intel_sentence
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    call_sid,
                    caller_id,
                    chapter_id,
                    client_type,
                    difficulty,
                    session_intel_sentence,
                ),
            )
            session = await self._get_session_tx(call_sid)
        if session is None:  # pragma: no cover - defensive
            raise RuntimeError(f"failed to create session {call_sid!r}")
        return session

    async def _get_session_tx(self, call_sid: str) -> CallSessionRecord | None:
        row = await self._db.fetchone(
            "SELECT * FROM call_sessions WHERE call_sid = ?", (call_sid,)
        )
        return self._row_to_record(row) if row else None

    async def get_session(self, call_sid: str) -> CallSessionRecord | None:
        async with self._db.read():
            return await self._get_session_tx(call_sid)

    async def get_latest_released_session(
        self, caller_id: str, chapter_id: str | None = None
    ) -> CallSessionRecord | None:
        # Only unlock if the caller's most recent session released intel; older wins expire once a new call starts.
        async with self._db.read():
            if chapter_id is not None:
                row = await self._db.fetchone(
                    """
                    SELECT * FROM call_sessions
                     WHERE caller_id = ? AND chapter_id = ?
                     ORDER BY created_at DESC, rowid DESC
                     LIMIT 1
                    """,
                    (caller_id, chapter_id),
                )
            else:
                row = await self._db.fetchone(
                    """
                    SELECT * FROM call_sessions
                     WHERE caller_id = ?
                     ORDER BY created_at DESC, rowid DESC
                     LIMIT 1
                    """,
                    (caller_id,),
                )
            if not row:
                return None
            record = self._row_to_record(row)
            return record if record.intel_released else None

    async def set_intel_released(
        self, call_sid: str, released: bool = True
    ) -> None:
        async with self._db.transaction():
            await self._db.execute(
                "UPDATE call_sessions SET intel_released = ? WHERE call_sid = ?",
                (1 if released else 0, call_sid),
            )

    async def mark_intel_verified(self, call_sid: str) -> None:
        async with self._db.transaction():
            await self._db.execute(
                "UPDATE call_sessions SET intel_verified = 1 WHERE call_sid = ?",
                (call_sid,),
            )

    async def record_call_duration(self, call_sid: str, duration_sec: int) -> int:
        if duration_sec < 0:
            raise ValueError("duration_sec must be non-negative")
        async with self._db.transaction():
            session = await self._get_session_tx(call_sid)
            if session is None:
                return 0

            final_duration = max(session.duration_sec, int(duration_sec))
            delta = final_duration - session.duration_sec
            if delta <= 0:
                return 0

            await self._db.execute(
                "UPDATE call_sessions SET duration_sec = ? WHERE call_sid = ?",
                (final_duration, call_sid),
            )
            await self._finops._add_daily_seconds_tx(session.caller_id, delta)
            return delta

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
        final_state_json = (
            final_state
            if isinstance(final_state, str)
            else json.dumps(final_state or {})
        )
        async with self._db.transaction():
            existing = await self._get_session_tx(call_sid)
            previous_duration = existing.duration_sec if existing else 0
            final_duration = max(previous_duration, int(duration_sec))

            await self._db.execute(
                """
                UPDATE call_sessions
                   SET call_status = ?,
                       final_state_json = ?,
                       duration_sec = ?,
                       intel_released = COALESCE(?, intel_released),
                       intel_verified = COALESCE(?, intel_verified),
                       ended_at = datetime('now')
                 WHERE call_sid = ?
                """,
                (
                    call_status,
                    final_state_json,
                    final_duration,
                    None if intel_released is None else int(intel_released),
                    None if intel_verified is None else int(intel_verified),
                    call_sid,
                ),
            )

            delta = final_duration - previous_duration
            if existing is not None and delta > 0:
                await self._finops._add_daily_seconds_tx(existing.caller_id, delta)


class SQLiteFlagRepo:
    """Persistent key-value flags including the global FinOps kill switch."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_flag(
        self, flag_key: str, default: str | None = None
    ) -> str | None:
        async with self._db.read():
            row = await self._db.fetchone(
                "SELECT flag_value FROM system_flags WHERE flag_key = ?", (flag_key,)
            )
            return row["flag_value"] if row else default

    async def set_flag(self, flag_key: str, flag_value: str) -> None:
        async with self._db.transaction():
            await self._db.execute(
                """
                INSERT INTO system_flags (flag_key, flag_value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(flag_key) DO UPDATE SET
                    flag_value = excluded.flag_value,
                    updated_at = datetime('now')
                """,
                (flag_key, flag_value),
            )

    async def is_kill_switch_active(self) -> bool:
        value = await self.get_flag("kill_switch_active", "false")
        return (value or "false").strip().lower() == "true"

    async def set_kill_switch(self, active: bool) -> None:
        await self.set_flag("kill_switch_active", "true" if active else "false")


class SQLiteCustomStoryRepo:
    """Owner-scoped, 24h TTL persistence for generated custom StoryPacks."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def save_custom_story(
        self,
        *,
        story_id: str,
        caller_id: str,
        chapter_id: str,
        story_json: str,
        expires_at: str,
    ) -> None:
        now_iso = datetime.now(UTC).isoformat()
        async with self._db.transaction():
            # Prune expired rows lazily on insert (zero background cron needed).
            await self._db.execute(
                "DELETE FROM custom_stories WHERE expires_at <= ?", (now_iso,)
            )
            await self._db.execute(
                """
                INSERT INTO custom_stories (story_id, caller_id, chapter_id, story_json, expires_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (story_id, caller_id, chapter_id, story_json, expires_at),
            )

    async def get_custom_story(self, story_id: str, caller_id: str) -> str | None:
        now_iso = datetime.now(UTC).isoformat()
        async with self._db.read():
            row = await self._db.fetchone(
                """
                SELECT story_json FROM custom_stories
                 WHERE story_id = ? AND caller_id = ? AND expires_at > ?
                """,
                (story_id, caller_id, now_iso),
            )
            return str(row["story_json"]) if row else None
