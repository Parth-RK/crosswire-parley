"""Deterministic psychological state math, typed memory, and adaptive tactic selector.

The Fast LLM never mutates state; it only receives the selected tactic and
private situational read. Every function here is pure and returns a new model.
"""

from __future__ import annotations

from app.domain.models.chapter import ChapterProfile, DifficultyConfig, StoryPack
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
    RelationshipStage,
    ReturningCallerContext,
    StateDelta,
    StateVector,
    TacticID,
)
from app.domain.services.economics import (
    MAX_LEVERAGE_DISCOUNT,
    compute_deal_grade,
    compute_effective_floor,
    compute_required_earnest_usd,
    derive_tier_economics,
    parse_spoken_usd,
    required_earnest_pct,
    round_speech,
)
from app.domain.services.identity import (
    RecencyBucket,
    names_match,
    recency_bucket,
    relationship_stat_offsets,
    sanitize_caller_name,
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
    story: StoryPack | None = None,
) -> StateVector:
    """Hydrate a fresh state vector from chapter tier defaults + caller memory."""
    config = chapter.difficulty_config(difficulty)
    outcome = last_outcome
    if outcome is None and returning_context is not None:
        outcome = returning_context.last_outcome

    suspicion = config.suspicion
    patience = config.patience
    compliance = config.compliance
    stage = RelationshipStage.STRANGER
    score_start = 0.20
    known_name: str | None = None
    recency: RecencyBucket = "none"
    probe_kind = "none"

    if returning_context is not None:
        stage = returning_context.relationship_stage
        score_start = returning_context.relationship_score
        known_name = returning_context.known_name
        d_comp, d_susp, d_pat = relationship_stat_offsets(stage)
        compliance = clamp01(compliance + d_comp)
        suspicion = clamp01(suspicion + d_susp)
        patience = clamp01(patience + d_pat)
        if returning_context.last_call_ended_at:
            recency, _ = recency_bucket(returning_context.last_call_ended_at)
        if (
            returning_context.last_outcome == CallStatus.WON.value
            and returning_context.last_intel_verified
            and recency in ("immediate", "recent")
        ):
            probe_kind = "verified_followup"
        elif (
            returning_context.last_outcome in (
                CallStatus.LOST_SUSPICION.value,
                CallStatus.LOST_PATIENCE.value,
                CallStatus.LOST_SOLD_TO_RIVAL.value,
            )
            and recency == "immediate"
        ):
            probe_kind = "immediate_redial"

    if outcome in (CallStatus.LOST_SUSPICION.value, "HUNG_UP"):
        suspicion = clamp01(suspicion + 0.10)

    active_story = story or chapter.get_preset_story(session_story_id) or chapter.default_story()
    econ = derive_tier_economics(
        active_story.economics if active_story is not None else None,
        difficulty,
    )
    earnest_pct = required_earnest_pct(stage, difficulty)

    return StateVector(
        call_sid=call_sid,
        caller_id=caller_id,
        chapter_id=chapter.chapter_id,
        difficulty=difficulty,
        turn_count=0,
        eval_seq=0,
        time_limit_sec=config.time_limit_sec,
        time_remaining_sec=config.time_limit_sec,
        compliance=compliance,
        suspicion=suspicion,
        patience=patience,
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
        relationship_stage=stage,
        relationship_score_start=score_start,
        known_name=known_name,
        callback_recency=recency,
        callback_probe_kind=probe_kind,
        intel_released=False,
        call_status=CallStatus.ACTIVE,
        market_clearing_price_usd=econ.market_clearing_price_usd,
        broker_walkaway_floor_usd=econ.broker_walkaway_floor_usd,
        rival_ceiling_usd=econ.rival_ceiling_usd,
        caller_budget_cap_usd=econ.caller_budget_cap_usd,
        broker_current_ask_usd=econ.broker_opening_ask_usd,
        rival_bid_current_usd=econ.rival_bid_start_usd,
        required_earnest_pct=earnest_pct,
        settlement_status="UNFUNDED",
    )


def terminal_status(state: StateVector, chapter: ChapterProfile) -> CallStatus | None:
    """Highest-priority terminal check, with two-pillar win gate (trust + verified payment)."""
    config = chapter.difficulty_config(state.difficulty)
    if state.time_remaining_sec <= 0:
        return CallStatus.LOST_SOLD_TO_RIVAL
    if state.suspicion >= 1.0:
        return CallStatus.LOST_SUSPICION
    if state.patience <= 0.0:
        return CallStatus.LOST_PATIENCE
    if (
        state.compliance >= config.win_threshold
        and (
            state.market_clearing_price_usd <= 0
            or state.settlement_status in ("PAYMENT_VERIFIED", "SETTLED")
        )
    ):
        return CallStatus.WON
    return None


def _apply_deal_economics(
    state: StateVector,
    cleaned: EvaluatorOutput,
    config: DifficultyConfig,
    *,
    name_mismatch: bool,
    followup_addressed: bool,
) -> tuple[dict[str, object], float, float, float, list[str]]:
    """Deterministic Python-owned deal, offer, leverage discount, and cheap-talk logic."""
    if state.market_clearing_price_usd <= 0:
        return {}, 0.0, 0.0, 0.0, []

    sig = cleaned.signals
    notes: list[str] = []
    extra_susp = 0.0
    extra_pat = 0.0
    extra_lev = 0.0

    # 1. Non-cash leverage discount (clamped strictly to [0.00, 0.15])
    disc = state.leverage_discount_pct
    if cleaned.primary_move is MoveType.LEVERAGE_PLAY and sig.move_strength >= 0.60 and sig.credibility >= 0.55:
        disc += 0.04
    elif cleaned.primary_move is MoveType.EMPATHY_OR_RAPPORT and sig.rapport >= 0.65 and sig.credibility >= 0.60:
        disc += 0.03
    if followup_addressed and not state.follow_up_addressed:
        disc += 0.03
    if cleaned.conflict_kind is ConflictKind.HARD_FACT_LIE or name_mismatch:
        disc -= 0.05

    bluff_count = state.bluff_paid_count
    settlement_status = state.settlement_status
    escrow_pin = state.escrow_pin

    # 2. Hard zero-trust block on cheap-talk payment claims
    if (
        cleaned.claimed_payment_sent
        and settlement_status in ("UNFUNDED", "TERMS_AGREED", "SHORTFALL")
    ):
        bluff_count += 1
        disc -= 0.05 if bluff_count >= 2 else 0.0
        if bluff_count == 1:
            extra_susp += 0.08 * config.suspicion_multiplier
            extra_pat -= 0.05
            notes.append("Unverified payment claim rejected")
        else:
            extra_susp += 0.16 * config.suspicion_multiplier
            extra_pat -= 0.08
            extra_lev += 0.08
            notes.append("Repeat payment bluff flagged")

    disc = _clamp(round(disc, 4), 0.0, MAX_LEVERAGE_DISCOUNT)
    eff_floor = compute_effective_floor(state.broker_walkaway_floor_usd, disc)

    # 3. Spoken PIN verification when escrow is staged
    if settlement_status == "ESCROW_STAGED" and escrow_pin and cleaned.escrow_pin_spoken:
        spoken_digits = "".join(ch for ch in cleaned.escrow_pin_spoken if ch.isdigit())
        if spoken_digits == escrow_pin:
            settlement_status = "PAYMENT_VERIFIED"
            notes.append("Escrow PIN verified")

    # 4. Offer parsing & ZOPA transitions (ASR stutters hold prior offer untouched)
    quoted = state.quoted_offer_usd
    committed = state.committed_offer_usd
    req_earnest = state.required_earnest_usd
    rival_bid = state.rival_bid_current_usd
    broker_ask = state.broker_current_ask_usd
    budget_exceeded = state.budget_exceeded_flag
    rail = state.payment_rail

    parsed_usd = parse_spoken_usd(
        cleaned.offer_extraction,
        rival_bid_current_usd=rival_bid,
        broker_current_ask_usd=broker_ask,
    )
    if cleaned.offer_extraction.payment_rail != "none":
        rail = cleaned.offer_extraction.payment_rail

    if parsed_usd is not None:
        quoted = parsed_usd
        if state.caller_budget_cap_usd > 0 and parsed_usd > state.caller_budget_cap_usd:
            budget_exceeded = True
            extra_susp += 0.06 * config.suspicion_multiplier
            notes.append("Offer exceeds authorized budget")
        else:
            budget_exceeded = False
            if parsed_usd < rival_bid:
                extra_pat -= 0.03
                notes.append("Offer below rival band")
            elif parsed_usd < eff_floor:
                # Cautious bounded rival step-up; never infinitely doubles.
                rival_step = round_speech(max(rival_bid, parsed_usd * 1.03))
                rival_bid = min(state.rival_ceiling_usd, rival_step) if state.rival_ceiling_usd > 0 else rival_step
                notes.append("Offer in range — rival active")
            else:
                committed = parsed_usd
                broker_ask = min(broker_ask, parsed_usd) if broker_ask > 0 else parsed_usd
                req_earnest = compute_required_earnest_usd(committed, state.required_earnest_pct)
                if settlement_status == "UNFUNDED":
                    settlement_status = "TERMS_AGREED"
                    notes.append("Terms agreed — stage escrow")
                elif settlement_status == "SHORTFALL" and state.escrow_staged_usd >= req_earnest:
                    settlement_status = "ESCROW_STAGED"
    elif cleaned.offer_extraction.asr_ambiguous:
        notes.append("Unclear amount — prior offer held")

    # Gentle convergence of ask toward market anchor on credible moves
    if (
        broker_ask > eff_floor
        and cleaned.primary_move in (MoveType.LEVERAGE_PLAY, MoveType.EMPATHY_OR_RAPPORT)
        and sig.credibility >= 0.65
    ):
        broker_ask = max(eff_floor, round_speech(broker_ask * 0.96))

    updates: dict[str, object] = {
        "leverage_discount_pct": disc,
        "bluff_paid_count": bluff_count,
        "settlement_status": settlement_status,
        "quoted_offer_usd": quoted,
        "committed_offer_usd": committed,
        "required_earnest_usd": req_earnest,
        "rival_bid_current_usd": rival_bid,
        "broker_current_ask_usd": broker_ask,
        "budget_exceeded_flag": budget_exceeded,
        "payment_rail": rail,
    }
    return updates, extra_susp, extra_pat, extra_lev, notes


def _should_ask_caller_name(
    state: StateVector,
    evaluation: EvaluatorOutput,
    next_tactic: TacticID,
    returning_context: ReturningCallerContext | None,
) -> bool:
    if state.known_name or state.session_given_name or state.asked_name_this_call:
        return False
    if next_tactic in (
        *TERMINAL_TACTICS,
        TacticID.COMMITMENT_TRAP,
        TacticID.FRAME_CONTROL,
        TacticID.ARTIFICIAL_URGENCY,
    ):
        return False
    if state.suspicion >= 0.50 or state.patience <= 0.40:
        return False
    if evaluation.primary_move in (MoveType.HOSTILE_OR_INJECT, MoveType.BEG_OR_UNDERCUT):
        return False
    profile = state.caller_profile
    if profile.archetype in (
        CallerArchetype.ADVERSARIAL_INJECTOR,
        CallerArchetype.AGGRESSIVE_BULLY,
    ):
        return False

    total_calls = returning_context.total_calls if returning_context is not None else 0
    if state.difficulty in (Difficulty.EASY, Difficulty.MEDIUM):
        warm_turn = (
            state.turn_count >= 2
            and profile.ema_rapport >= 0.58
            and profile.ema_credibility >= 0.55
        )
        returning_turn = total_calls >= 1 and state.turn_count >= 1
        return warm_turn or returning_turn

    return state.turn_count >= 3 and (
        state.relationship_score_start >= 0.38 or profile.ema_rapport >= 0.65
    )


def apply_turn(
    state: StateVector,
    evaluation: EvaluatorOutput,
    chapter: ChapterProfile,
    *,
    returning_context: ReturningCallerContext | None = None,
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
                "consecutive_eval_failures": state.consecutive_eval_failures + 1,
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

    sig = cleaned.signals
    identity_safe = sig.asr_clarity >= 0.55 and sig.injection_risk < 0.40
    next_session_name = state.session_given_name
    next_known_name = state.known_name
    name_mismatch = state.name_mismatch_detected
    name_mismatch_value = state.name_mismatch_value
    extra_susp = 0.0
    extra_pat = 0.0
    next_probe_kind = state.callback_probe_kind
    next_repeat_reqs = state.last_intel_repeat_requests
    next_followup_addressed = state.follow_up_addressed

    if identity_safe:
        claim = cleaned.caller_identity_claim
        if claim.claim_kind == "self_name" and claim.confidence >= 0.70:
            sanitized = sanitize_caller_name(
                claim.name,
                banned_phrases=chapter.persona.banned_phrases,
                npc_codename=chapter.npc_codename,
            )
            if sanitized:
                existing_name = next_known_name or next_session_name
                if not existing_name:
                    next_session_name = sanitized
                    reason_tags = [*reason_tags, f"Name given: {sanitized}"][:3]
                elif names_match(existing_name, sanitized):
                    if not next_session_name:
                        next_session_name = existing_name
                else:
                    name_mismatch = True
                    name_mismatch_value = sanitized
                    extra_susp += 0.08 * config.suspicion_multiplier
                    next_probe_kind = "name_swap"
                    reason_tags = [*reason_tags, "Name changed from prior call"][:3]

        if (
            cleaned.follow_up_status in ("worked", "failed", "needs_more")
            and state.callback_probe_kind == "verified_followup"
        ):
            next_followup_addressed = True

        if (
            cleaned.last_intel_request
            and returning_context is not None
            and returning_context.last_intel_released
        ):
            next_repeat_reqs += 1
            if not returning_context.last_intel_verified:
                next_probe_kind = "unverified_repeat_guard"
                extra_pat -= 0.03 if next_repeat_reqs == 1 else 0.05
                reason_tags = [*reason_tags, "Unverified lead repeat refused"][:3]
            else:
                next_probe_kind = "verified_repeat_tease"

    deal_updates, deal_susp, deal_pat, deal_lev, deal_notes = _apply_deal_economics(
        state,
        cleaned,
        config,
        name_mismatch=name_mismatch and not state.name_mismatch_detected,
        followup_addressed=next_followup_addressed,
    )
    extra_susp += deal_susp
    extra_pat += deal_pat
    if deal_notes:
        reason_tags = [*deal_notes, *reason_tags][:3]

    updated = state.model_copy(
        update={
            "eval_seq": state.eval_seq + 1,
            "compliance": clamp01(state.compliance + delta.compliance),
            "suspicion": clamp01(state.suspicion + delta.suspicion + extra_susp),
            "patience": clamp01(state.patience + delta.patience + extra_pat),
            "leverage_exposed": clamp01(
                state.leverage_exposed + delta.leverage_exposed + deal_lev
            ),
            "caller_lies_detected": state.caller_lies_detected + (1 if is_hard_lie else 0),
            "last_contradiction_detail": persisted_contradiction,
            "last_conflict_kind": cleaned.conflict_kind,
            "last_conflict_detail": conflict_detail,
            "last_move": cleaned.primary_move.value,
            "last_tone": cleaned.caller_tone.value,
            "last_delta": StateDelta(
                compliance=delta.compliance,
                suspicion=delta.suspicion + extra_susp,
                patience=delta.patience + extra_pat,
                leverage_exposed=delta.leverage_exposed + deal_lev,
            ),
            "last_reason_tags": reason_tags,
            "last_private_read": cleaned.private_read,
            "last_probe_target": cleaned.probe_target,
            "last_audio_clarity_low": asr_low,
            "last_evaluation_failed": False,
            "consecutive_eval_failures": 0,
            "memory_entries": merged_entries,
            "memory_flags": project_memory_flags(merged_entries),
            "caller_profile": updated_profile,
            "known_name": next_known_name,
            "session_given_name": next_session_name,
            "name_mismatch_detected": name_mismatch,
            "name_mismatch_value": name_mismatch_value,
            "callback_probe_kind": next_probe_kind,
            "last_intel_repeat_requests": next_repeat_reqs,
            "follow_up_addressed": next_followup_addressed,
            "should_ask_name": False,
            **deal_updates,
        },
        deep=True,
    )

    status = terminal_status(updated, chapter)
    if status is not None:
        tactic = TERMINAL_BY_STATUS[status]
        extra_win: dict[str, object] = {}
        if status is CallStatus.WON:
            settled_price = updated.committed_offer_usd or updated.quoted_offer_usd
            eff_pct, grade = compute_deal_grade(
                settled_price_usd=settled_price,
                market_clearing_price_usd=updated.market_clearing_price_usd,
                caller_budget_cap_usd=updated.caller_budget_cap_usd,
            )
            extra_win = {
                "settlement_status": "SETTLED" if updated.market_clearing_price_usd > 0 else updated.settlement_status,
                "deal_efficiency_pct": eff_pct,
                "deal_grade": grade,
            }
        return updated.model_copy(
            update={
                "call_status": status,
                "active_tactic": tactic,
                "intel_released": status is CallStatus.WON or updated.intel_released,
                "tactic_history": [*updated.tactic_history, tactic],
                "should_ask_name": False,
                **extra_win,
            }
        )

    # Hold at FINAL_TEST when trust cleared win_threshold but payment is not yet verified.
    if (
        updated.market_clearing_price_usd > 0
        and updated.compliance >= config.win_threshold
        and updated.settlement_status not in ("PAYMENT_VERIFIED", "SETTLED")
    ):
        return updated.model_copy(
            update={
                "active_tactic": TacticID.FINAL_TEST,
                "tactic_history": [*updated.tactic_history, TacticID.FINAL_TEST],
                "should_ask_name": False,
            }
        )

    next_tactic = select_tactic(updated, cleaned, chapter)
    ask_name = _should_ask_caller_name(
        updated, cleaned, next_tactic, returning_context
    )
    return updated.model_copy(
        update={
            "active_tactic": next_tactic,
            "tactic_history": [*updated.tactic_history, next_tactic],
            "should_ask_name": ask_name,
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
