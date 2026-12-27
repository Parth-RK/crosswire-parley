"""Concrete SQLite implementations of FinOpsRepo, MemoryRepo, SessionRepo, FlagRepo."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from app.application.ports.repositories import (
    CallerRelationshipRecord,
    CallSessionRecord,
    DealSettlementRecord,
)
from app.domain.models.state import (
    Difficulty,
    RelationshipStage,
    ReturningCallerContext,
)
from app.domain.services.identity import (
    DECRYPT_VERIFIED_BONUS,
    INITIAL_RELATIONSHIP_SCORE,
    stage_for_score,
)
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

    async def copy_daily_seconds(
        self, from_caller_id: str, to_caller_id: str
    ) -> int:
        """Carry today's used quota to a rotated identity so burn-ID resets cannot bypass caps."""
        today = utc_today()
        async with self._db.transaction():
            source_used = await self._ensure_today_tx(from_caller_id)
            target_used = await self._ensure_today_tx(to_caller_id)
            preserved = max(source_used, target_used)
            await self._db.execute(
                """
                UPDATE caller_finops
                   SET daily_seconds_used = ?,
                       last_call_date = ?,
                       updated_at = datetime('now')
                 WHERE caller_id = ?
                """,
                (preserved, today, to_caller_id),
            )
            return preserved


class SQLiteRelationshipRepo:
    """Chapter-wide NPC relationship and identity memory repository."""

    def __init__(self, db: Database) -> None:
        self._db = db

    @staticmethod
    def _row_to_record(row: Any) -> CallerRelationshipRecord:
        raw_stage = str(row["relationship_stage"] or RelationshipStage.STRANGER.value)
        try:
            stage = RelationshipStage(raw_stage)
        except ValueError:
            stage = RelationshipStage.STRANGER
        intel_verified = bool(row["last_intel_verified"])
        return CallerRelationshipRecord(
            caller_id=row["caller_id"],
            chapter_id=row["chapter_id"],
            known_name=row["known_name"] or None,
            claimed_aliases=tuple(_load_json_list(row["claimed_aliases"])),
            relationship_score=float(
                INITIAL_RELATIONSHIP_SCORE
                if row["relationship_score"] is None
                else row["relationship_score"]
            ),
            relationship_stage=stage,
            total_calls=int(row["total_calls"] or 0),
            wins=int(row["wins"] or 0),
            consecutive_suspicion_losses=int(row["consecutive_suspicion_losses"] or 0),
            last_outcome=row["last_outcome"] or "NONE",
            last_call_sid=row["last_call_sid"] or None,
            last_story_id=row["last_story_id"] or None,
            last_call_ended_at=row["last_call_ended_at"] or None,
            last_verdict_code=(row["last_verdict_code"] or None) if intel_verified else None,
            last_intel_verified=intel_verified,
        )

    async def _ensure_row_tx(self, caller_id: str, chapter_id: str) -> None:
        await self._db.execute(
            """
            INSERT OR IGNORE INTO caller_relationships (caller_id, chapter_id)
            VALUES (?, ?)
            """,
            (caller_id, chapter_id),
        )

    async def _get_tx(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord:
        await self._ensure_row_tx(caller_id, chapter_id)
        row = await self._db.fetchone(
            """
            SELECT * FROM caller_relationships
             WHERE caller_id = ? AND chapter_id = ?
            """,
            (caller_id, chapter_id),
        )
        assert row is not None
        return self._row_to_record(row)

    async def get_relationship(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord:
        async with self._db.transaction():
            return await self._get_tx(caller_id, chapter_id)

    async def _record_call_start_tx(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord:
        await self._ensure_row_tx(caller_id, chapter_id)
        await self._db.execute(
            """
            UPDATE caller_relationships
               SET total_calls = total_calls + 1,
                   updated_at = datetime('now')
             WHERE caller_id = ? AND chapter_id = ?
            """,
            (caller_id, chapter_id),
        )
        return await self._get_tx(caller_id, chapter_id)

    async def record_call_start(
        self, caller_id: str, chapter_id: str
    ) -> CallerRelationshipRecord:
        async with self._db.transaction():
            return await self._record_call_start_tx(caller_id, chapter_id)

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
    ) -> CallerRelationshipRecord:
        if outcome is not None and outcome not in VALID_OUTCOMES:
            raise ValueError(f"invalid outcome: {outcome!r}")
        async with self._db.transaction():
            current = await self._get_tx(caller_id, chapter_id)
            merged_aliases = _dedupe([*current.claimed_aliases, *aliases])
            next_name = current.known_name or (known_name.strip() if known_name else None)
            next_wins = current.wins + (1 if outcome == "WON" else 0)
            if outcome == "LOST_SUSPICION":
                next_streak = current.consecutive_suspicion_losses + 1
            elif outcome in ("WON", "LOST_PATIENCE", "LOST_SOLD_TO_RIVAL"):
                next_streak = 0
            else:
                next_streak = current.consecutive_suspicion_losses

            next_score = max(0.0, min(1.0, round(current.relationship_score + score_delta, 4)))
            next_stage = stage_for_score(next_score, next_streak)

            if clear_verdict:
                next_verdict: str | None = None
                next_verified = False
            else:
                next_verified = (
                    current.last_intel_verified
                    if last_intel_verified is None
                    else bool(last_intel_verified)
                )
                next_verdict = (
                    last_verdict_code
                    if last_verdict_code is not None and next_verified
                    else (current.last_verdict_code if next_verified else None)
                )

            await self._db.execute(
                """
                UPDATE caller_relationships
                   SET known_name = ?,
                       claimed_aliases = ?,
                       relationship_score = ?,
                       relationship_stage = ?,
                       wins = ?,
                       consecutive_suspicion_losses = ?,
                       last_outcome = ?,
                       last_call_sid = COALESCE(?, last_call_sid),
                       last_story_id = COALESCE(?, last_story_id),
                       last_call_ended_at = COALESCE(?, last_call_ended_at),
                       last_verdict_code = ?,
                       last_intel_verified = ?,
                       updated_at = datetime('now')
                 WHERE caller_id = ? AND chapter_id = ?
                """,
                (
                    next_name,
                    json.dumps(merged_aliases),
                    next_score,
                    next_stage.value,
                    next_wins,
                    next_streak,
                    outcome or current.last_outcome,
                    last_call_sid,
                    last_story_id,
                    last_call_ended_at,
                    next_verdict,
                    1 if next_verified else 0,
                    caller_id,
                    chapter_id,
                ),
            )
            return await self._get_tx(caller_id, chapter_id)

    async def _apply_verified_bonus_tx(
        self,
        caller_id: str,
        chapter_id: str,
        call_sid: str,
        *,
        verdict_code: str | None = None,
    ) -> None:
        current = await self._get_tx(caller_id, chapter_id)
        next_score = max(
            0.0, min(1.0, round(current.relationship_score + DECRYPT_VERIFIED_BONUS, 4))
        )
        next_stage = stage_for_score(next_score, current.consecutive_suspicion_losses)
        is_latest = current.last_call_sid == call_sid
        await self._db.execute(
            """
            UPDATE caller_relationships
               SET relationship_score = ?,
                   relationship_stage = ?,
                   last_intel_verified = CASE WHEN ? THEN 1 ELSE last_intel_verified END,
                   last_verdict_code = CASE WHEN ? THEN ? ELSE last_verdict_code END,
                   updated_at = datetime('now')
             WHERE caller_id = ? AND chapter_id = ?
            """,
            (
                next_score,
                next_stage.value,
                1 if is_latest else 0,
                1 if is_latest else 0,
                verdict_code or None,
                caller_id,
                chapter_id,
            ),
        )


class SQLiteMemoryRepo:
    """Story-scoped returning-caller memory repository."""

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
        intel_verified = bool(row["last_intel_verified"])
        return ReturningCallerContext(
            caller_id=row["caller_id"],
            chapter_id=row["chapter_id"],
            last_outcome=row["last_outcome"] or "NONE",
            last_difficulty=Difficulty(row["last_difficulty"] or "MEDIUM"),
            claimed_aliases=_load_json_list(row["claimed_aliases"]),
            exposed_weaknesses=_load_json_list(row["exposed_weaknesses"]),
            total_attempts=int(row["total_attempts"] or 0),
            wins=int(row["wins"] or 0),
            last_call_sid=row["last_call_sid"] or None,
            last_story_id=row["last_story_id"] or None,
            last_lead_id=row["last_lead_id"] or None,
            last_verdict_code=(row["last_verdict_code"] or None) if intel_verified else None,
            last_intel_released=bool(row["last_intel_released"]),
            last_intel_verified=intel_verified,
            last_call_ended_at=row["last_call_ended_at"] or None,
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
        if outcome is not None and outcome not in VALID_OUTCOMES:
            raise ValueError(f"invalid outcome: {outcome!r}")
        if difficulty is not None and difficulty not in VALID_DIFFICULTIES:
            raise ValueError(f"invalid difficulty: {difficulty!r}")

        async with self._db.transaction():
            current = await self._get_caller_memory_tx(caller_id, chapter_id)
            merged_aliases = _dedupe([*current.claimed_aliases, *aliases])
            merged_weaknesses = _dedupe([*current.exposed_weaknesses, *weaknesses])
            next_wins = current.wins + (1 if increment_wins else 0)
            next_released = (
                current.last_intel_released
                if last_intel_released is None
                else bool(last_intel_released)
            )
            if clear_verdict:
                next_verified = False
                next_verdict: str | None = None
            else:
                next_verified = (
                    current.last_intel_verified
                    if last_intel_verified is None
                    else bool(last_intel_verified)
                )
                next_verdict = (
                    last_verdict_code
                    if last_verdict_code is not None and next_verified
                    else (current.last_verdict_code if next_verified else None)
                )

            await self._db.execute(
                """
                UPDATE caller_chapter_memory
                   SET last_outcome = ?,
                       last_difficulty = ?,
                       claimed_aliases = ?,
                       exposed_weaknesses = ?,
                       wins = ?,
                       last_call_sid = COALESCE(?, last_call_sid),
                       last_story_id = COALESCE(?, last_story_id),
                       last_lead_id = COALESCE(?, last_lead_id),
                       last_verdict_code = ?,
                       last_intel_released = ?,
                       last_intel_verified = ?,
                       last_call_ended_at = COALESCE(?, last_call_ended_at),
                       updated_at = datetime('now')
                 WHERE caller_id = ? AND chapter_id = ?
                """,
                (
                    outcome or current.last_outcome,
                    difficulty or current.last_difficulty.value,
                    json.dumps(merged_aliases),
                    json.dumps(merged_weaknesses),
                    next_wins,
                    last_call_sid,
                    last_story_id,
                    last_lead_id,
                    next_verdict,
                    1 if next_released else 0,
                    1 if next_verified else 0,
                    last_call_ended_at,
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
        relationship_repo: SQLiteRelationshipRepo | None = None,
    ) -> None:
        self._db = db
        self._finops = finops_repo or SQLiteFinOpsRepo(db)
        self._memory = memory_repo or SQLiteMemoryRepo(db)
        self._relationships = relationship_repo or SQLiteRelationshipRepo(db)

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
        memory_scope_key: str | None = None,
        record_attempt: bool = True,
    ) -> CallSessionRecord:
        if client_type not in VALID_CLIENT_TYPES:
            raise ValueError(f"invalid client_type: {client_type!r}")
        if difficulty not in VALID_DIFFICULTIES:
            raise ValueError(f"invalid difficulty: {difficulty!r}")

        async with self._db.transaction():
            if record_attempt:
                await self._memory._record_call_start_tx(
                    caller_id, memory_scope_key or chapter_id, difficulty
                )
                await self._relationships._record_call_start_tx(caller_id, chapter_id)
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

    async def mark_intel_verified(
        self,
        call_sid: str,
        *,
        verdict_code: str | None = None,
        award_bonus: bool = True,
    ) -> bool:
        async with self._db.transaction():
            cursor = await self._db.execute(
                "UPDATE call_sessions SET intel_verified = 1 WHERE call_sid = ? AND intel_verified = 0",
                (call_sid,),
            )
            if cursor.rowcount != 1:
                return False
            session = await self._get_session_tx(call_sid)
            if session is not None and award_bonus:
                await self._relationships._apply_verified_bonus_tx(
                    session.caller_id,
                    session.chapter_id,
                    call_sid,
                    verdict_code=verdict_code,
                )
                await self._db.execute(
                    """
                    UPDATE caller_chapter_memory
                       SET last_intel_verified = 1,
                           last_verdict_code = ?,
                           updated_at = datetime('now')
                     WHERE caller_id = ? AND last_call_sid = ?
                    """,
                    (verdict_code or None, session.caller_id, call_sid),
                )
            return True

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


class SQLiteDealSettlementRepo:
    """Idempotent escrow settlement audit log."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_by_idempotency_key(
        self, call_sid: str, idempotency_key: str
    ) -> DealSettlementRecord | None:
        async with self._db.read():
            row = await self._db.fetchone(
                """
                SELECT call_sid, caller_id, idempotency_key, amount_usd, rail, escrow_ref, status
                  FROM deal_settlements
                 WHERE call_sid = ? AND idempotency_key = ?
                """,
                (call_sid, idempotency_key),
            )
            if not row:
                return None
            return DealSettlementRecord(
                call_sid=row["call_sid"],
                caller_id=row["caller_id"],
                idempotency_key=row["idempotency_key"],
                amount_usd=int(row["amount_usd"]),
                rail=row["rail"],
                escrow_ref=row["escrow_ref"],
                status=row["status"],
            )

    async def record_settlement(self, record: DealSettlementRecord) -> None:
        async with self._db.transaction():
            await self._db.execute(
                """
                INSERT INTO deal_settlements (
                    call_sid, caller_id, idempotency_key, amount_usd, rail, escrow_ref, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.call_sid,
                    record.caller_id,
                    record.idempotency_key,
                    record.amount_usd,
                    record.rail,
                    record.escrow_ref,
                    record.status,
                ),
            )
