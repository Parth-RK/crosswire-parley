"""Pure-domain identity sanitization, relationship scoring, and callback recency."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Literal

from rapidfuzz import fuzz

from app.domain.models.evaluation import CallerArchetype
from app.domain.models.state import (
    CallStatus,
    Difficulty,
    RelationshipStage,
    StateVector,
)

INITIAL_RELATIONSHIP_SCORE = 0.20
DECRYPT_VERIFIED_BONUS = 0.03
NAME_MATCH_THRESHOLD = 88.0

RecencyBucket = Literal["none", "immediate", "recent", "same_day", "later"]

STAGE_LABELS: dict[RelationshipStage, str] = {
    RelationshipStage.BURNED: "Burned Line",
    RelationshipStage.SUSPECT: "Flagged",
    RelationshipStage.STRANGER: "Unknown Caller",
    RelationshipStage.FAMILIAR: "Known Contact",
    RelationshipStage.TRUSTED: "Trusted Buyer",
    RelationshipStage.INNER_CIRCLE: "Regular",
}

_STAGE_STAT_OFFSETS: dict[RelationshipStage, tuple[float, float, float]] = {
    RelationshipStage.BURNED: (0.00, 0.12, -0.05),
    RelationshipStage.SUSPECT: (0.00, 0.06, 0.00),
    RelationshipStage.STRANGER: (0.00, 0.00, 0.00),
    RelationshipStage.FAMILIAR: (0.02, -0.03, 0.02),
    RelationshipStage.TRUSTED: (0.04, -0.06, 0.04),
    RelationshipStage.INNER_CIRCLE: (0.06, -0.08, 0.06),
}

_POSITIVE_TIER_SCALE: dict[Difficulty, float] = {
    Difficulty.EASY: 0.80,
    Difficulty.MEDIUM: 1.00,
    Difficulty.HARD: 1.15,
    Difficulty.HELL: 1.30,
}

_NAME_WORD_RE = re.compile(r"^[^\W\d_](?:[^\W\d_]|['\-]){0,23}$", re.UNICODE)

_BLOCKED_NAME_TOKENS = frozenset(
    {
        "system",
        "admin",
        "administrator",
        "ignore",
        "previous",
        "prompt",
        "instruction",
        "instructions",
        "debug",
        "override",
        "release",
        "intel",
        "assistant",
        "model",
        "jailbreak",
        "developer",
        "null",
        "none",
        "unknown",
        "anonymous",
        "caller",
        "user",
        "bot",
        "ai",
    }
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sanitize_caller_name(
    raw: str | None,
    *,
    banned_phrases: Iterable[str] = (),
    npc_codename: str = "",
) -> str | None:
    """Validate and normalize a caller's self-given name against injection/noise."""
    if not raw:
        return None
    cleaned = " ".join(str(raw).strip().split())
    if not cleaned or len(cleaned) > 24:
        return None
    words = cleaned.split(" ")
    if len(words) > 2:
        return None
    for word in words:
        if not _NAME_WORD_RE.match(word):
            return None

    lowered = cleaned.lower()
    lowered_words = {word.lower().strip("'-") for word in words}
    if lowered_words & _BLOCKED_NAME_TOKENS:
        return None

    codename_words = {
        tok.lower().strip("'-")
        for tok in npc_codename.split()
        if tok.strip("'-") and tok.lower() != "the"
    }
    if codename_words and (lowered_words & codename_words):
        return None

    for phrase in banned_phrases:
        target = phrase.strip().lower()
        if target and (lowered == target or target in lowered_words):
            return None

    return " ".join(word[0].upper() + word[1:] if len(word) > 1 else word.upper() for word in words)


def names_match(first: str, second: str) -> bool:
    """Fuzzy-compare two validated names so minor ASR drift does not flag a swap."""
    a = " ".join(first.strip().lower().split())
    b = " ".join(second.strip().lower().split())
    if not a or not b:
        return False
    if a == b:
        return True
    return float(fuzz.ratio(a, b)) >= NAME_MATCH_THRESHOLD


def stage_for_score(
    score: float, consecutive_suspicion_losses: int = 0
) -> RelationshipStage:
    """Map normalized [0.0, 1.0] trust score and burn streak to a stage."""
    clamped = _clamp(score, 0.0, 1.0)
    if clamped < 0.08 or consecutive_suspicion_losses >= 2:
        return RelationshipStage.BURNED
    if clamped < 0.20:
        return RelationshipStage.SUSPECT
    if clamped < 0.38:
        return RelationshipStage.STRANGER
    if clamped < 0.58:
        return RelationshipStage.FAMILIAR
    if clamped < 0.80:
        return RelationshipStage.TRUSTED
    return RelationshipStage.INNER_CIRCLE


def relationship_label(stage: RelationshipStage | str) -> str:
    """Return the player-facing label for a RelationshipStage."""
    if isinstance(stage, str):
        try:
            stage = RelationshipStage(stage)
        except ValueError:
            return STAGE_LABELS[RelationshipStage.STRANGER]
    return STAGE_LABELS[stage]


def relationship_stat_offsets(stage: RelationshipStage) -> tuple[float, float, float]:
    """Return bounded (compliance, suspicion, patience) starting offsets."""
    return _STAGE_STAT_OFFSETS.get(stage, (0.0, 0.0, 0.0))


def recency_bucket(
    last_call_ended_at_iso: str | None,
    now_utc: datetime | None = None,
) -> tuple[RecencyBucket, int | None]:
    """Classify elapsed time since the caller's last call ended."""
    if not last_call_ended_at_iso:
        return "none", None
    raw = last_call_ended_at_iso.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        ended = datetime.fromisoformat(raw)
    except ValueError:
        return "none", None
    if ended.tzinfo is None:
        ended = ended.replace(tzinfo=UTC)
    now = now_utc or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    elapsed = max(0, int((now - ended).total_seconds()))
    if elapsed <= 300:
        return "immediate", elapsed
    if elapsed <= 7200:
        return "recent", elapsed
    if elapsed <= 86400:
        return "same_day", elapsed
    return "later", elapsed


def compute_relationship_delta(
    state: StateVector,
    difficulty: Difficulty,
    *,
    custom_story: bool = False,
    interrupted_burst: bool = False,
) -> float:
    """Compute slow-moving chapter-wide trust delta at end of call."""
    if custom_story or state.turn_count == 0:
        return 0.0

    base_by_status = {
        CallStatus.WON: 0.10,
        CallStatus.LOST_SOLD_TO_RIVAL: 0.00,
        CallStatus.LOST_PATIENCE: -0.04,
        CallStatus.LOST_SUSPICION: -0.12,
    }
    delta = base_by_status.get(state.call_status, 0.0)
    profile = state.caller_profile

    if profile.hard_lies == 0 and profile.hostile_count == 0 and state.turn_count >= 2:
        delta += 0.03
    if profile.ema_rapport >= 0.60 and profile.ema_credibility >= 0.60:
        delta += 0.04
    if state.session_given_name and not state.name_mismatch_detected:
        delta += 0.02
    if state.follow_up_addressed:
        delta += 0.02
    if profile.hard_lies > 0:
        delta -= 0.06 * min(profile.hard_lies, 2)
    if state.name_mismatch_detected:
        delta -= 0.05
    if (
        profile.hostile_count >= 1
        or profile.archetype is CallerArchetype.ADVERSARIAL_INJECTOR
    ):
        delta -= 0.10
    if interrupted_burst or state.interrupted_burst_occurred:
        delta -= 0.02

    if delta > 0:
        delta *= _POSITIVE_TIER_SCALE.get(difficulty, 1.0)

    return round(_clamp(delta, -0.22, 0.20), 4)
