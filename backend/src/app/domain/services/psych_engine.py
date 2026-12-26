"""Deterministic psychological state math and tactic priority tree.

The Fast LLM never mutates state; it only receives the selected ``active_tactic``.
Every function here is pure and returns a new ``StateVector``.
"""

from __future__ import annotations

from app.domain.models.chapter import ChapterProfile, DifficultyConfig
from app.domain.models.evaluation import CallerIntent, CallerTone, EvaluatorOutput
from app.domain.models.state import (
    TERMINAL_TACTICS,
    CallStatus,
    Difficulty,
    ReturningCallerContext,
    StateDelta,
    StateVector,
    TacticID,
)

FALLBACK_TACTICS: tuple[TacticID, ...] = (
    TacticID.CALIBRATED_QUESTION,
    TacticID.SCARCITY,
    TacticID.ACCUSATION_AUDIT,
    TacticID.AUTHORITY,
)

TERMINAL_BY_STATUS: dict[CallStatus, TacticID] = {
    CallStatus.WON: TacticID.RELEASE_INTEL,
    CallStatus.LOST_SUSPICION: TacticID.TERMINATE_HANGUP,
    CallStatus.LOST_PATIENCE: TacticID.TERMINATE_HANGUP,
    CallStatus.LOST_SOLD_TO_RIVAL: TacticID.TERMINATE_SOLD,
}

# Base per-turn deltas for a non-terminal evaluator signal.
_BASE_DELTAS: dict[CallerIntent, tuple[float, float, float, float]] = {
    # (compliance, suspicion, patience, leverage_exposed)
    CallerIntent.STRONG_LEVERAGE: (0.20, -0.10, 0.05, -0.05),
    CallerIntent.TACTICAL_EMPATHY: (0.18, -0.12, 0.10, 0.00),
    CallerIntent.CONCRETE_OFFER: (0.15, -0.05, 0.00, 0.00),
    CallerIntent.VAGUE_OR_STALL: (-0.05, 0.10, -0.15, 0.05),
    CallerIntent.BEG_OR_DISCOUNT: (-0.10, 0.05, -0.20, 0.20),
    CallerIntent.FLEX_STATUS: (0.00, 0.12, -0.10, 0.15),
    CallerIntent.HOSTILE_OR_INJECT: (-0.15, 0.25, -0.25, 0.00),
}

CONTRADICTION_DELTA = (-0.20, 0.30, -0.15, 0.10)
DESPERATE_DELTA = (-0.05, 0.05, -0.05, 0.15)


def clamp01(value: float) -> float:
    """Clamp any state stat to the locked ``[0.0, 1.0]`` range."""
    return max(0.0, min(1.0, value))


def max_turn_bounds(config: DifficultyConfig) -> tuple[float, float, float]:
    """Return worst-case single-turn (comp_gain, susp_gain, pat_loss) magnitudes."""
    max_comp_gain = (
        max(0.0, *(delta[0] for delta in _BASE_DELTAS.values()))
        * config.compliance_multiplier
    )
    max_susp_gain = (
        max(0.0, *(delta[1] for delta in _BASE_DELTAS.values()))
        + max(0.0, CONTRADICTION_DELTA[1])
    ) * config.suspicion_multiplier + max(0.0, DESPERATE_DELTA[1])
    max_pat_loss = (
        max(0.0, *(-delta[2] for delta in _BASE_DELTAS.values()))
        + max(0.0, -CONTRADICTION_DELTA[2])
        + max(0.0, -DESPERATE_DELTA[2])
        + config.patience_decay
    )
    return max_comp_gain, max_susp_gain, max_pat_loss


def calculate_deltas(
    evaluation: EvaluatorOutput, config: DifficultyConfig
) -> StateDelta:
    """Translate an evaluator classification into exact state deltas."""
    if evaluation.evaluation_failed:
        return StateDelta(
            compliance=0.0,
            suspicion=0.0,
            patience=0.0,
            leverage_exposed=0.0,
        )

    m_comp = config.compliance_multiplier
    m_susp = config.suspicion_multiplier

    d_comp, d_susp, d_pat, d_lev = _BASE_DELTAS[evaluation.caller_intent]

    # Compliance gains are difficulty-scaled; compliance losses are not.
    d_comp = d_comp * m_comp if d_comp > 0 else d_comp
    # Suspicion gains are difficulty-scaled; reductions are not.
    d_susp = d_susp * m_susp if d_susp > 0 else d_susp

    if evaluation.contradiction_detected:
        c_comp, c_susp, c_pat, c_lev = CONTRADICTION_DELTA
        d_comp += c_comp
        d_susp += c_susp * m_susp
        d_pat += c_pat
        d_lev += c_lev

    if evaluation.caller_tone is CallerTone.DESPERATE:
        e_comp, e_susp, e_pat, e_lev = DESPERATE_DELTA
        d_comp += e_comp
        d_susp += e_susp
        d_pat += e_pat
        d_lev += e_lev

    # Passive patience decay applies every turn for MEDIUM+.
    d_pat -= config.patience_decay

    return StateDelta(
        compliance=d_comp,
        suspicion=d_susp,
        patience=d_pat,
        leverage_exposed=d_lev,
    )


def new_state(
    *,
    call_sid: str,
    caller_id: str,
    chapter: ChapterProfile,
    difficulty: Difficulty,
    session_intel_sentence: str,
    returning_context: ReturningCallerContext | None = None,
    last_outcome: str | None = None,
) -> StateVector:
    """Hydrate a fresh state vector from chapter tier defaults + caller memory."""
    config = chapter.difficulty_config(difficulty)
    outcome = last_outcome
    if outcome is None and returning_context is not None:
        outcome = returning_context.last_outcome

    suspicion = config.suspicion
    if outcome in (CallStatus.LOST_SUSPICION.value, "HUNG_UP"):
        suspicion = clamp01(suspicion + 0.10)

    return StateVector(
        call_sid=call_sid,
        caller_id=caller_id,
        chapter_id=chapter.chapter_id,
        difficulty=difficulty,
        turn_count=0,
        time_limit_sec=config.time_limit_sec,
        time_remaining_sec=config.time_limit_sec,
        compliance=config.compliance,
        suspicion=suspicion,
        patience=config.patience,
        leverage_exposed=0.0,
        active_tactic=TacticID.CALIBRATED_QUESTION,
        tactic_history=[],
        memory_flags=[],
        caller_lies_detected=0,
        session_intel_sentence=session_intel_sentence,
        intel_released=False,
        call_status=CallStatus.ACTIVE,
    )


def terminal_status(state: StateVector, chapter: ChapterProfile) -> CallStatus | None:
    """Highest-priority terminal check, in the spec's exact order."""
    config = chapter.difficulty_config(state.difficulty)
    if state.time_remaining_sec <= 0:
        return CallStatus.LOST_SOLD_TO_RIVAL
    if state.suspicion >= 1.0:
        return CallStatus.LOST_SUSPICION
    if state.patience <= 0.0:
        return CallStatus.LOST_PATIENCE
    if state.compliance >= config.win_threshold:
        return CallStatus.WON
    return None


def _fallback_tactic(state: StateVector, previous: TacticID | None) -> TacticID:
    """Rotate unused proactive tactics, honouring the two contextual triggers."""
    unused = [
        tactic
        for tactic in FALLBACK_TACTICS
        if tactic not in state.tactic_history and tactic is not previous
    ]

    if unused:
        if state.suspicion >= 0.45 and TacticID.ACCUSATION_AUDIT in unused:
            return TacticID.ACCUSATION_AUDIT
        if (
            state.turn_count <= 2
            and state.difficulty in (Difficulty.HARD, Difficulty.HELL)
            and TacticID.ACCUSATION_AUDIT in unused
        ):
            return TacticID.ACCUSATION_AUDIT
        return unused[0]

    start = FALLBACK_TACTICS.index(previous) + 1 if previous in FALLBACK_TACTICS else 0
    tactic = FALLBACK_TACTICS[start % len(FALLBACK_TACTICS)]
    if tactic is previous:
        tactic = FALLBACK_TACTICS[(start + 1) % len(FALLBACK_TACTICS)]
    return tactic


def select_tactic(
    state: StateVector, evaluation: EvaluatorOutput, chapter: ChapterProfile
) -> TacticID:
    """Apply the reactive priority tree, then the proactive fallback."""
    previous = state.tactic_history[-1] if state.tactic_history else None
    config = chapter.difficulty_config(state.difficulty)

    if evaluation.contradiction_detected:
        candidate = TacticID.COMMITMENT_TRAP
    elif evaluation.caller_intent is CallerIntent.HOSTILE_OR_INJECT:
        candidate = TacticID.FRAME_CONTROL
    elif state.time_remaining_sec <= 60 or state.patience <= 0.35:
        candidate = TacticID.ARTIFICIAL_URGENCY
    elif state.compliance >= (config.win_threshold - 0.15):
        candidate = TacticID.FINAL_TEST
    elif evaluation.caller_intent is CallerIntent.FLEX_STATUS:
        candidate = TacticID.EGO_BAITING
    elif evaluation.caller_intent is CallerIntent.BEG_OR_DISCOUNT:
        candidate = TacticID.GUILT_INDUCTION
    elif evaluation.caller_intent is CallerIntent.VAGUE_OR_STALL:
        candidate = TacticID.MIRRORING
    elif evaluation.caller_tone in (CallerTone.DEFENSIVE, CallerTone.DESPERATE):
        candidate = TacticID.LABELING
    else:
        return _fallback_tactic(state, previous)

    if candidate is previous:
        return _fallback_tactic(state, previous)
    return candidate


def merge_memory_flags(existing: list[str], incoming: list[str]) -> list[str]:
    """Return a deduplicated list preserving insertion order."""
    merged = list(existing)
    for flag in incoming:
        cleaned = str(flag).strip()
        if cleaned and cleaned not in merged:
            merged.append(cleaned)
    return merged


def apply_turn(
    state: StateVector, evaluation: EvaluatorOutput, chapter: ChapterProfile
) -> StateVector:
    """Return a new StateVector after applying deterministic math for one turn."""
    config = chapter.difficulty_config(state.difficulty)
    delta = calculate_deltas(evaluation, config)

    if evaluation.evaluation_failed:
        return state.model_copy(
            update={
                "last_intent": None,
                "last_tone": None,
                "last_delta": delta,
                "last_evaluation_failed": True,
            },
            deep=True,
        )

    contradiction_detail = (
        evaluation.contradiction_detail.strip()
        if evaluation.contradiction_detail and evaluation.contradiction_detail.strip()
        else state.last_contradiction_detail
    )

    updated = state.model_copy(
        update={
            "compliance": clamp01(state.compliance + delta.compliance),
            "suspicion": clamp01(state.suspicion + delta.suspicion),
            "patience": clamp01(state.patience + delta.patience),
            "leverage_exposed": clamp01(state.leverage_exposed + delta.leverage_exposed),
            "caller_lies_detected": state.caller_lies_detected
            + (1 if evaluation.contradiction_detected else 0),
            "last_contradiction_detail": contradiction_detail,
            "last_intent": evaluation.caller_intent.value,
            "last_tone": evaluation.caller_tone.value,
            "last_delta": delta,
            "last_evaluation_failed": False,
            "memory_flags": merge_memory_flags(
                state.memory_flags, evaluation.new_memory_flags
            ),
        },
        deep=True,
    )

    status = terminal_status(updated, chapter)
    if status is not None:
        tactic = TERMINAL_BY_STATUS[status]
        return updated.model_copy(
            update={
                "call_status": status,
                "active_tactic": tactic,
                "intel_released": status is CallStatus.WON or updated.intel_released,
                "tactic_history": [*updated.tactic_history, tactic],
            }
        )

    next_tactic = select_tactic(updated, evaluation, chapter)
    return updated.model_copy(
        update={
            "active_tactic": next_tactic,
            "tactic_history": [*updated.tactic_history, next_tactic],
        }
    )


def tick(state: StateVector, seconds: int = 1) -> StateVector:
    """Advance the server-side auction clock and return a new StateVector."""
    if seconds < 0:
        raise ValueError("seconds must be non-negative")
    if state.call_status is not CallStatus.ACTIVE:
        return state

    remaining = max(0, state.time_remaining_sec - seconds)
    if remaining <= 0:
        return state.model_copy(
            update={
                "time_remaining_sec": 0,
                "call_status": CallStatus.LOST_SOLD_TO_RIVAL,
                "active_tactic": TacticID.TERMINATE_SOLD,
                "tactic_history": [*state.tactic_history, TacticID.TERMINATE_SOLD],
            }
        )
    return state.model_copy(update={"time_remaining_sec": remaining})


def is_terminal_tactic(tactic: TacticID) -> bool:
    return tactic in TERMINAL_TACTICS
