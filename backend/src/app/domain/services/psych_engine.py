"""Deterministic psychological state math, typed memory, and adaptive tactic selector.

The Fast LLM never mutates state; it only receives the selected tactic and
private situational read. Every function here is pure and returns a new model.
"""

from __future__ import annotations

from app.domain.models.chapter import ChapterProfile, DifficultyConfig
from app.domain.models.evaluation import (
    CallerArchetype,
    CallerTone,
    ConflictKind,
    EvaluatorOutput,
    MemoryKind,
    MemoryUpdate,
    MoveType,
)
from app.domain.models.state import (
    TERMINAL_TACTICS,
    CallerProfile,
    CallStatus,
    Difficulty,
    MemoryEntry,
    ReturningCallerContext,
    StateDelta,
    StateVector,
    TacticID,
)

ACTIVE_TACTICS: tuple[TacticID, ...] = (
    TacticID.CALIBRATED_QUESTION,
    TacticID.SCARCITY,
    TacticID.ACCUSATION_AUDIT,
    TacticID.AUTHORITY,
    TacticID.MIRRORING,
    TacticID.LABELING,
    TacticID.EGO_BAITING,
    TacticID.GUILT_INDUCTION,
    TacticID.FRAME_CONTROL,
    TacticID.ARTIFICIAL_URGENCY,
    TacticID.COMMITMENT_TRAP,
    TacticID.FINAL_TEST,
)

TERMINAL_BY_STATUS: dict[CallStatus, TacticID] = {
    CallStatus.WON: TacticID.RELEASE_INTEL,
    CallStatus.LOST_SUSPICION: TacticID.TERMINATE_HANGUP,
    CallStatus.LOST_PATIENCE: TacticID.TERMINATE_HANGUP,
    CallStatus.LOST_SOLD_TO_RIVAL: TacticID.TERMINATE_SOLD,
}

BASE_MOVES: dict[MoveType, tuple[float, float, float, float]] = {
    # (compliance, suspicion, patience, leverage_exposed)
    MoveType.LEVERAGE_PLAY: (0.20, -0.10, 0.05, -0.05),
    MoveType.EMPATHY_OR_RAPPORT: (0.18, -0.12, 0.10, 0.00),
    MoveType.OFFER_OR_CONCESSION: (0.15, -0.05, 0.02, 0.00),
    MoveType.CLARIFICATION: (0.00, -0.02, -0.02, 0.00),
    MoveType.PUSH_OR_TEST: (0.04, 0.04, -0.04, -0.02),
    MoveType.HEDGING_OR_STALL: (-0.05, 0.09, -0.13, 0.05),
    MoveType.BEG_OR_UNDERCUT: (-0.10, 0.05, -0.18, 0.18),
    MoveType.STATUS_FLEX: (0.00, 0.12, -0.10, 0.14),
    MoveType.HOSTILE_OR_INJECT: (-0.15, 0.25, -0.22, 0.00),
}

_EMA_ALPHA = 0.45
_ASR_CLEAR_THRESHOLD = 0.45


def clamp01(value: float) -> float:
    """Clamp any state stat to the locked ``[0.0, 1.0]`` range."""
    return max(0.0, min(1.0, value))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _normalize_key(raw: str) -> str:
    return raw.strip().lower().replace(" ", "_")[:48]


def _human_key(key: str) -> str:
    return key.replace("_", " ").strip()


def max_turn_bounds(config: DifficultyConfig) -> tuple[float, float, float]:
    """Return worst-case single-turn (comp_gain, susp_gain, pat_loss) magnitudes."""
    return (
        0.22 * config.compliance_multiplier,
        0.35 * config.suspicion_multiplier,
        0.28 + config.patience_decay,
    )


def project_memory_flags(entries: list[MemoryEntry]) -> list[str]:
    """Project typed entries into legacy flat strings for backwards compatibility."""
    flags: list[str] = []
    for entry in entries:
        if entry.kind is MemoryKind.ASR_UNCLEAR:
            continue
        sep = "=" if entry.kind in (MemoryKind.FACT, MemoryKind.TERM) else ":"
        label = f"{entry.key}{sep}{entry.value}"
        if label not in flags:
            flags.append(label)
    return flags


def merge_memory_entries(
    existing: list[MemoryEntry],
    updates: list[MemoryUpdate],
    turn_count: int,
    *,
    asr_low: bool = False,
) -> list[MemoryEntry]:
    """Merge incoming typed updates while preserving original FACTs and updating TERMs."""
    facts: list[MemoryEntry] = [e for e in existing if e.kind is MemoryKind.FACT]
    terms: list[MemoryEntry] = [e for e in existing if e.kind is MemoryKind.TERM]
    tells: list[MemoryEntry] = [e for e in existing if e.kind is MemoryKind.TELL]
    unclears: list[MemoryEntry] = [
        e for e in existing if e.kind is MemoryKind.ASR_UNCLEAR
    ]

    for upd in updates:
        key = _normalize_key(upd.key)
        value = upd.value.strip()[:80]
        if not key or not value:
            continue

        if upd.kind is MemoryKind.ASR_UNCLEAR:
            unclears = [u for u in unclears if u.key != key]
            unclears.append(
                MemoryEntry(
                    kind=MemoryKind.ASR_UNCLEAR,
                    key=key,
                    value=value,
                    confidence=upd.confidence,
                    turn_recorded=turn_count,
                )
            )
            continue

        if asr_low and upd.kind is MemoryKind.FACT:
            continue

        if upd.kind is MemoryKind.TERM:
            idx = next((i for i, t in enumerate(terms) if t.key == key), None)
            if idx is not None:
                prev = terms[idx]
                supersedes = prev.value if prev.value.lower() != value.lower() else prev.supersedes
                terms[idx] = MemoryEntry(
                    kind=MemoryKind.TERM,
                    key=key,
                    value=value,
                    confidence=upd.confidence,
                    turn_recorded=turn_count,
                    supersedes=supersedes,
                )
            else:
                terms.append(
                    MemoryEntry(
                        kind=MemoryKind.TERM,
                        key=key,
                        value=value,
                        confidence=upd.confidence,
                        turn_recorded=turn_count,
                    )
                )
        elif upd.kind is MemoryKind.FACT:
            # Keep the first recorded FACT so later lies can always be contrasted cleanly.
            if not any(f.key == key for f in facts):
                facts.append(
                    MemoryEntry(
                        kind=MemoryKind.FACT,
                        key=key,
                        value=value,
                        confidence=upd.confidence,
                        turn_recorded=turn_count,
                    )
                )
        elif upd.kind is MemoryKind.TELL and not any(
            t.key == key and t.value.lower() == value.lower() for t in tells
        ):
            tells.append(
                MemoryEntry(
                    kind=MemoryKind.TELL,
                    key=key,
                    value=value,
                    confidence=upd.confidence,
                    turn_recorded=turn_count,
                )
            )

    if not asr_low and any(u.kind is not MemoryKind.ASR_UNCLEAR for u in updates):
        unclears = []

    return [*facts[-12:], *terms[-8:], *tells[-8:], *unclears[-2:]]


def sanitize_evaluation(
    state: StateVector | None, evaluation: EvaluatorOutput
) -> tuple[EvaluatorOutput, list[str]]:
    """Apply deterministic pre-scoring guards before deltas or memory updates."""
    if evaluation.evaluation_failed:
        return evaluation, []

    sig = evaluation.signals
    notes: list[str] = []
    move = evaluation.primary_move
    conflict = evaluation.conflict_kind
    severity = clamp01(evaluation.conflict_severity)
    rapport = sig.rapport

    if sig.injection_risk >= 0.70:
        move = MoveType.HOSTILE_OR_INJECT
        rapport = 0.0
        notes.append("Injection attempt blocked")

    if sig.asr_clarity < _ASR_CLEAR_THRESHOLD:
        conflict = ConflictKind.ASR_NOISE
        severity = 0.0
        notes.append("Low audio clarity — ignored")
    elif conflict in (ConflictKind.SOFT_INCONSISTENCY, ConflictKind.HARD_FACT_LIE):
        key = _normalize_key(evaluation.conflict_fact_key or "")
        entries = state.memory_entries if state is not None else []
        has_fact = bool(key) and any(
            e.kind is MemoryKind.FACT and e.key == key for e in entries
        )
        has_term = bool(key) and any(
            e.kind is MemoryKind.TERM and e.key == key for e in entries
        )
        if has_term and not has_fact:
            conflict = ConflictKind.BARGAINING_SHIFT
            severity = 0.0
            notes.append(f"Term updated: {_human_key(key)}")
        elif (
            conflict is ConflictKind.HARD_FACT_LIE
            and not has_fact
            and severity < 0.75
        ):
            conflict = ConflictKind.SOFT_INCONSISTENCY
            notes.append("Unverified drift — probed, not accused")

    cleaned_sig = sig.model_copy(update={"rapport": rapport})
    cleaned = evaluation.model_copy(
        update={
            "primary_move": move,
            "conflict_kind": conflict,
            "conflict_severity": severity,
            "signals": cleaned_sig,
        }
    )
    return cleaned, notes


def _build_reason_tags(
    evaluation: EvaluatorOutput, guard_notes: list[str]
) -> list[str]:
    tags: list[str] = list(guard_notes)
    sig = evaluation.signals
    if sig.asr_clarity < _ASR_CLEAR_THRESHOLD:
        return tags[:3]

    if evaluation.conflict_kind is ConflictKind.BARGAINING_SHIFT and not any(
        t.startswith("Term updated:") for t in tags
    ):
        tags.append("Bid adjusted (normal bargaining)")
    elif evaluation.conflict_kind is ConflictKind.HARD_FACT_LIE:
        label = _human_key(evaluation.conflict_fact_key or "claim")
        tags.append(f"Fact conflict: {label}")
    elif evaluation.conflict_kind is ConflictKind.SOFT_INCONSISTENCY:
        tags.append("Minor inconsistency noticed")

    if (
        evaluation.primary_move
        in (MoveType.LEVERAGE_PLAY, MoveType.OFFER_OR_CONCESSION)
        and sig.move_strength >= 0.70
        and sig.credibility >= 0.60
    ):
        tags.append("Strong concrete terms")
    elif evaluation.primary_move is MoveType.EMPATHY_OR_RAPPORT and sig.rapport >= 0.60:
        tags.append("Credible framing")
    elif sig.evasion >= 0.55:
        tags.append("Evasive on last question")
    elif sig.hesitation >= 0.55:
        tags.append("Hesitation noted")
    elif sig.desperation >= 0.55:
        tags.append("Desperation detected")
    return tags[:3]


def calculate_deltas(
    evaluation: EvaluatorOutput,
    config: DifficultyConfig,
    *,
    state: StateVector | None = None,
) -> StateDelta:
    """Translate a validated evaluator read into clamped deterministic deltas."""
    if evaluation.evaluation_failed:
        return StateDelta(
            compliance=0.0, suspicion=0.0, patience=0.0, leverage_exposed=0.0
        )

    cleaned, _ = sanitize_evaluation(state, evaluation)
    sig = cleaned.signals

    if sig.asr_clarity < _ASR_CLEAR_THRESHOLD:
        return StateDelta(compliance=0.0, suspicion=0.0, patience=-0.03, leverage_exposed=0.0)

    m_comp = config.compliance_multiplier
    m_susp = config.suspicion_multiplier
    b_comp, b_susp, b_pat, b_lev = BASE_MOVES[cleaned.primary_move]

    if b_comp > 0:
        quality = (0.55 + 0.45 * sig.move_strength) * (0.60 + 0.40 * sig.credibility)
        d_comp = b_comp * quality * m_comp
        d_susp = b_susp * (0.60 + 0.40 * sig.credibility)
        d_pat = b_pat
    else:
        intensity = 0.60 + 0.40 * max(sig.move_strength, sig.injection_risk)
        d_comp = b_comp * intensity
        d_susp = (b_susp * intensity * m_susp) if b_susp > 0 else b_susp
        d_pat = b_pat * intensity if b_pat < 0 else b_pat
    d_lev = b_lev

    s = clamp01(cleaned.conflict_severity)
    if cleaned.conflict_kind is ConflictKind.MINOR_HEDGE:
        d_comp += -0.03 * s
        d_susp += 0.05 * s * m_susp
        d_pat += -0.03 * s
        d_lev += 0.04 * s
    elif cleaned.conflict_kind is ConflictKind.SOFT_INCONSISTENCY:
        d_comp += -0.08 * s
        d_susp += 0.12 * s * m_susp
        d_pat += -0.06 * s
        d_lev += 0.06 * s
    elif cleaned.conflict_kind is ConflictKind.HARD_FACT_LIE:
        s_eff = max(0.55, s)
        d_comp += -0.20 * s_eff
        d_susp += 0.30 * s_eff * m_susp
        d_pat += -0.12 * s_eff
        d_lev += 0.10 * s_eff

    if sig.evasion > 0.40:
        d_susp += 0.06 * (sig.evasion - 0.40) * m_susp
        d_pat -= 0.08 * (sig.evasion - 0.40)
    if sig.hesitation > 0.50:
        d_lev += 0.10 * (sig.hesitation - 0.50)
    if sig.desperation > 0.40:
        d_comp -= 0.05 * sig.desperation
        d_susp += 0.04 * sig.desperation * m_susp
        d_pat -= 0.04 * sig.desperation
        d_lev += 0.15 * sig.desperation
    if (
        sig.rapport > 0.60
        and sig.injection_risk < 0.30
        and cleaned.conflict_kind
        not in (ConflictKind.SOFT_INCONSISTENCY, ConflictKind.HARD_FACT_LIE)
    ):
        d_susp -= 0.06 * (sig.rapport - 0.60)
        d_pat += 0.04 * (sig.rapport - 0.60)

    d_pat -= config.patience_decay

    max_comp, max_susp, max_pat_loss = max_turn_bounds(config)
    return StateDelta(
        compliance=_clamp(d_comp, -0.25, max_comp),
        suspicion=_clamp(d_susp, -0.14, max_susp),
        patience=_clamp(d_pat, -max_pat_loss, 0.10),
        leverage_exposed=_clamp(d_lev, -0.08, 0.22),
    )


def _ema(current: float, sample: float) -> float:
    return clamp01((1.0 - _EMA_ALPHA) * current + _EMA_ALPHA * sample)


def update_caller_profile(
    profile: CallerProfile, evaluation: EvaluatorOutput
) -> CallerProfile:
    """Update rolling behavioral EMA and classify the caller archetype."""
    sig = evaluation.signals
    if sig.asr_clarity < _ASR_CLEAR_THRESHOLD:
        return profile

    hard_lies = profile.hard_lies + (
        1 if evaluation.conflict_kind is ConflictKind.HARD_FACT_LIE else 0
    )
    soft_tells = profile.soft_tells + (
        1 if evaluation.conflict_kind is ConflictKind.SOFT_INCONSISTENCY else 0
    )
    hostile_count = profile.hostile_count + (
        1 if evaluation.primary_move is MoveType.HOSTILE_OR_INJECT else 0
    )
    status_flex_count = profile.status_flex_count + (
        1 if evaluation.primary_move is MoveType.STATUS_FLEX else 0
    )

    ema_evasion = _ema(profile.ema_evasion, sig.evasion)
    ema_credibility = _ema(profile.ema_credibility, sig.credibility)
    ema_hesitation = _ema(profile.ema_hesitation, sig.hesitation)
    ema_desperation = _ema(profile.ema_desperation, sig.desperation)
    ema_rapport = _ema(profile.ema_rapport, sig.rapport)

    if sig.injection_risk >= 0.60 or hostile_count >= 2:
        archetype = CallerArchetype.ADVERSARIAL_INJECTOR
    elif hard_lies >= 1 or (soft_tells >= 2 and ema_credibility < 0.45):
        archetype = CallerArchetype.SMOOTH_BLUFF
    elif status_flex_count >= 2 or (ema_rapport < 0.30 and sig.move_strength > 0.60):
        archetype = CallerArchetype.AGGRESSIVE_BULLY
    elif ema_desperation >= 0.50:
        archetype = CallerArchetype.DESPERATE_BUYER
    elif ema_hesitation >= 0.45 or (ema_evasion >= 0.45 and ema_credibility < 0.50):
        archetype = CallerArchetype.NERVOUS_AMATEUR
    elif ema_credibility >= 0.65 and ema_rapport >= 0.50:
        archetype = CallerArchetype.CREDIBLE_PRO
    else:
        archetype = CallerArchetype.UNKNOWN

    return CallerProfile(
        ema_evasion=ema_evasion,
        ema_credibility=ema_credibility,
        ema_hesitation=ema_hesitation,
        ema_desperation=ema_desperation,
        ema_rapport=ema_rapport,
        hard_lies=hard_lies,
        soft_tells=soft_tells,
        hostile_count=hostile_count,
        status_flex_count=status_flex_count,
        archetype=archetype,
    )


def conversation_phase(state: StateVector, config: DifficultyConfig) -> str:
    """Derive deterministic conversation arc phase."""
    if state.turn_count <= 2:
        return "OPENING"
    if state.compliance >= config.win_threshold - 0.15 or state.time_remaining_sec <= 60:
        return "CLOSING"
    if state.compliance >= config.win_threshold * 0.50:
        return "NEGOTIATION"
    return "PROBING"


def _situational_fit(
    tactic: TacticID,
    state: StateVector,
    evaluation: EvaluatorOutput,
    config: DifficultyConfig,
    phase: str,
) -> float:
    sig = evaluation.signals
    archetype = state.caller_profile.archetype
    move = evaluation.primary_move
    conflict = evaluation.conflict_kind
    score = 0.0

    if tactic is TacticID.COMMITMENT_TRAP:
        score += 1.60 if conflict is ConflictKind.HARD_FACT_LIE else -0.40
    elif tactic is TacticID.FRAME_CONTROL:
        if move is MoveType.HOSTILE_OR_INJECT or sig.injection_risk >= 0.50:
            score += 1.45
        if archetype is CallerArchetype.AGGRESSIVE_BULLY or move is MoveType.PUSH_OR_TEST:
            score += 0.55
    elif tactic is TacticID.ARTIFICIAL_URGENCY:
        if state.time_remaining_sec <= 60 or state.patience <= 0.35:
            score += 0.95
        if phase == "CLOSING":
            score += 0.30
    elif tactic is TacticID.FINAL_TEST:
        if state.compliance >= config.win_threshold - 0.15 and state.suspicion < 0.75:
            score += 1.10
    elif tactic is TacticID.CALIBRATED_QUESTION:
        if conflict is ConflictKind.SOFT_INCONSISTENCY:
            score += 0.80
        if phase in ("OPENING", "PROBING"):
            score += 0.55
        if archetype is CallerArchetype.SMOOTH_BLUFF:
            score += 0.45
    elif tactic is TacticID.LABELING:
        if (
            sig.hesitation >= 0.45
            or evaluation.caller_tone in (CallerTone.DEFENSIVE, CallerTone.DESPERATE)
            or archetype is CallerArchetype.NERVOUS_AMATEUR
        ):
            score += 0.75
    elif tactic is TacticID.MIRRORING:
        if move is MoveType.HEDGING_OR_STALL and sig.asr_clarity >= 0.70:
            score += 0.65 if sig.evasion >= 0.40 else 0.35
        elif sig.asr_clarity < 0.70:
            score -= 0.60
    elif tactic is TacticID.EGO_BAITING:
        if move is MoveType.STATUS_FLEX or archetype is CallerArchetype.AGGRESSIVE_BULLY:
            score += 0.75
    elif tactic is TacticID.GUILT_INDUCTION:
        if move is MoveType.BEG_OR_UNDERCUT:
            score += 0.75
    elif tactic is TacticID.SCARCITY:
        if phase == "NEGOTIATION" and move is MoveType.OFFER_OR_CONCESSION and sig.move_strength < 0.65:
            score += 0.50
        elif phase == "NEGOTIATION":
            score += 0.25
    elif tactic is TacticID.ACCUSATION_AUDIT:
        if state.suspicion >= 0.45 or (phase == "OPENING" and state.difficulty in (Difficulty.HARD, Difficulty.HELL)):
            score += 0.65
    elif tactic is TacticID.AUTHORITY:
        if move is MoveType.PUSH_OR_TEST or archetype is CallerArchetype.CREDIBLE_PRO:
            score += 0.50
        else:
            score += 0.20

    if state.difficulty in (Difficulty.HARD, Difficulty.HELL) and tactic in (
        TacticID.FRAME_CONTROL,
        TacticID.ACCUSATION_AUDIT,
    ):
        score += 0.12
    return score


def select_tactic(
    state: StateVector, evaluation: EvaluatorOutput, chapter: ChapterProfile
) -> TacticID:
    """Weighted utility selector with cooldown, fatigue, and deterministic tie-break."""
    if evaluation.signals.asr_clarity < _ASR_CLEAR_THRESHOLD:
        return TacticID.CALIBRATED_QUESTION

    config = chapter.difficulty_config(state.difficulty)
    phase = conversation_phase(state, config)
    history = state.tactic_history
    last = history[-1] if history else state.active_tactic
    two_ago = history[-2] if len(history) >= 2 else None

    best_tactic = TacticID.CALIBRATED_QUESTION
    best_key: tuple[float, int] | None = None

    for idx, tactic in enumerate(ACTIVE_TACTICS):
        if tactic is last and len(ACTIVE_TACTICS) > 1:
            continue
        score = _situational_fit(tactic, state, evaluation, config, phase)
        if tactic is two_ago:
            score -= 0.35
        score -= 0.18 * history.count(tactic)
        key = (round(score, 6), -idx)
        if best_key is None or key > best_key:
            best_key = key
            best_tactic = tactic

    return best_tactic


def new_state(
    *,
    call_sid: str,
    caller_id: str,
    chapter: ChapterProfile,
    difficulty: Difficulty,
    session_intel_sentence: str,
    session_story_id: str | None = None,
    session_lead_id: str | None = None,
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
        eval_seq=0,
        time_limit_sec=config.time_limit_sec,
        time_remaining_sec=config.time_limit_sec,
        compliance=config.compliance,
        suspicion=suspicion,
        patience=config.patience,
        leverage_exposed=0.0,
        active_tactic=TacticID.CALIBRATED_QUESTION,
        tactic_history=[],
        memory_entries=[],
        memory_flags=[],
        caller_profile=CallerProfile(),
        caller_lies_detected=0,
        session_intel_sentence=session_intel_sentence,
        session_story_id=session_story_id,
        session_lead_id=session_lead_id,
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


def apply_turn(
    state: StateVector, evaluation: EvaluatorOutput, chapter: ChapterProfile
) -> StateVector:
    """Return a new StateVector after applying deterministic math for one turn."""
    config = chapter.difficulty_config(state.difficulty)
    if evaluation.evaluation_failed:
        return state.model_copy(
            update={
                "eval_seq": state.eval_seq + 1,
                "last_move": None,
                "last_tone": None,
                "last_delta": StateDelta(
                    compliance=0.0, suspicion=0.0, patience=0.0, leverage_exposed=0.0
                ),
                "last_reason_tags": ["Evaluator unavailable — turn not scored"],
                "last_conflict_kind": ConflictKind.NONE,
                "last_conflict_detail": None,
                "last_private_read": "",
                "last_probe_target": "",
                "last_audio_clarity_low": False,
                "last_evaluation_failed": True,
            },
            deep=True,
        )

    cleaned, guard_notes = sanitize_evaluation(state, evaluation)
    delta = calculate_deltas(cleaned, config, state=state)
    asr_low = cleaned.signals.asr_clarity < _ASR_CLEAR_THRESHOLD
    reason_tags = _build_reason_tags(cleaned, guard_notes)

    is_hard_lie = cleaned.conflict_kind is ConflictKind.HARD_FACT_LIE
    conflict_detail = (
        cleaned.conflict_detail.strip()
        if cleaned.conflict_detail and cleaned.conflict_detail.strip()
        else None
    )
    persisted_contradiction = (
        conflict_detail
        if is_hard_lie and conflict_detail
        else state.last_contradiction_detail
    )

    merged_entries = merge_memory_entries(
        state.memory_entries,
        cleaned.memory_updates,
        state.turn_count,
        asr_low=asr_low,
    )
    updated_profile = update_caller_profile(state.caller_profile, cleaned)

    updated = state.model_copy(
        update={
            "eval_seq": state.eval_seq + 1,
            "compliance": clamp01(state.compliance + delta.compliance),
            "suspicion": clamp01(state.suspicion + delta.suspicion),
            "patience": clamp01(state.patience + delta.patience),
            "leverage_exposed": clamp01(state.leverage_exposed + delta.leverage_exposed),
            "caller_lies_detected": state.caller_lies_detected + (1 if is_hard_lie else 0),
            "last_contradiction_detail": persisted_contradiction,
            "last_conflict_kind": cleaned.conflict_kind,
            "last_conflict_detail": conflict_detail,
            "last_move": cleaned.primary_move.value,
            "last_tone": cleaned.caller_tone.value,
            "last_delta": delta,
            "last_reason_tags": reason_tags,
            "last_private_read": cleaned.private_read,
            "last_probe_target": cleaned.probe_target,
            "last_audio_clarity_low": asr_low,
            "last_evaluation_failed": False,
            "memory_entries": merged_entries,
            "memory_flags": project_memory_flags(merged_entries),
            "caller_profile": updated_profile,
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

    next_tactic = select_tactic(updated, cleaned, chapter)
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
