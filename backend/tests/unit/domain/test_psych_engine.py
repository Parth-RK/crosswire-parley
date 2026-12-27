"""Pure domain tests for adaptive scoring, typed memory, ASR shield, and tactic utility."""

from __future__ import annotations

import ast
import itertools
from pathlib import Path

import pytest

from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import (
    CallerArchetype,
    CallerTone,
    ConflictKind,
    EvaluatorOutput,
    MemoryKind,
    MemoryUpdate,
    MoveType,
    SituationalSignals,
)
from app.domain.models.state import (
    CallStatus,
    Difficulty,
    MemoryEntry,
    ReturningCallerContext,
    StateVector,
    TacticID,
)
from app.domain.services.psych_engine import (
    apply_turn,
    calculate_deltas,
    max_turn_bounds,
    new_state,
    sanitize_evaluation,
    terminal_status,
    tick,
)

SRC_APP = Path(__file__).resolve().parents[3] / "src" / "app"
FORBIDDEN_CORE_DEPS = {"fastapi", "twilio", "litellm", "aiosqlite", "starlette"}


def make_eval(
    move: MoveType = MoveType.OFFER_OR_CONCESSION,
    tone: CallerTone = CallerTone.CALM,
    *,
    conflict_kind: ConflictKind = ConflictKind.NONE,
    conflict_severity: float = 0.0,
    conflict_fact_key: str | None = None,
    conflict_detail: str | None = None,
    signals: SituationalSignals | None = None,
    memory_updates: list[MemoryUpdate] | None = None,
) -> EvaluatorOutput:
    return EvaluatorOutput(
        primary_move=move,
        caller_tone=tone,
        conflict_kind=conflict_kind,
        conflict_severity=conflict_severity,
        conflict_fact_key=conflict_fact_key,
        conflict_detail=conflict_detail,
        signals=signals or SituationalSignals(),
        memory_updates=memory_updates or [],
    )


def make_state(
    broker_profile: ChapterProfile, difficulty: Difficulty = Difficulty.MEDIUM
) -> StateVector:
    return new_state(
        call_sid="CA-TEST",
        caller_id="browser-test",
        chapter=broker_profile,
        difficulty=difficulty,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )


def test_domain_and_application_layers_have_zero_vendor_imports() -> None:
    for layer in ("domain", "application"):
        for py_file in (SRC_APP / layer).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        assert root not in FORBIDDEN_CORE_DEPS, (
                            f"{py_file} imports forbidden package {root!r}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0]
                    assert root not in FORBIDDEN_CORE_DEPS, (
                        f"{py_file} imports forbidden package {root!r}"
                    )


@pytest.mark.parametrize(
    ("difficulty", "comp", "susp", "patience", "decay"),
    [
        (Difficulty.EASY, 1.40, 0.60, 0.90, 0.00),
        (Difficulty.MEDIUM, 1.00, 1.00, 0.80, 0.02),
        (Difficulty.HARD, 0.80, 1.25, 0.70, 0.03),
        (Difficulty.HELL, 0.65, 1.50, 0.60, 0.05),
    ],
)
def test_starting_stats_and_multipliers(
    broker_profile: ChapterProfile,
    difficulty: Difficulty,
    comp: float,
    susp: float,
    patience: float,
    decay: float,
) -> None:
    state = make_state(broker_profile, difficulty)
    cfg = broker_profile.difficulty_config(difficulty)
    assert state.compliance == pytest.approx(cfg.compliance)
    assert state.suspicion == pytest.approx(cfg.suspicion)
    assert state.patience == pytest.approx(patience)
    assert cfg.compliance_multiplier == pytest.approx(comp)
    assert cfg.suspicion_multiplier == pytest.approx(susp)
    assert cfg.patience_decay == pytest.approx(decay)


def test_graded_deltas_scale_by_quality_and_respect_bounds(
    broker_profile: ChapterProfile,
) -> None:
    cfg = broker_profile.difficulty_config(Difficulty.MEDIUM)
    weak_offer = calculate_deltas(
        make_eval(
            MoveType.OFFER_OR_CONCESSION,
            signals=SituationalSignals(move_strength=0.2, credibility=0.2),
        ),
        cfg,
    )
    strong_offer = calculate_deltas(
        make_eval(
            MoveType.OFFER_OR_CONCESSION,
            signals=SituationalSignals(move_strength=0.9, credibility=0.9),
        ),
        cfg,
    )
    assert strong_offer.compliance > weak_offer.compliance > 0

    max_comp, max_susp, max_pat_loss = max_turn_bounds(cfg)
    extreme = calculate_deltas(
        make_eval(
            MoveType.HOSTILE_OR_INJECT,
            CallerTone.DESPERATE,
            conflict_kind=ConflictKind.HARD_FACT_LIE,
            conflict_severity=1.0,
            signals=SituationalSignals(
                move_strength=1.0, evasion=1.0, desperation=1.0, injection_risk=1.0
            ),
        ),
        cfg,
    )
    assert -0.25 <= extreme.compliance <= max_comp
    assert -0.14 <= extreme.suspicion <= max_susp
    assert -max_pat_loss <= extreme.patience <= 0.10
    assert -0.08 <= extreme.leverage_exposed <= 0.22


def test_term_conflict_is_downgraded_to_bargaining_shift(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.EASY).model_copy(
        update={
            "turn_count": 2,
            "memory_entries": [
                MemoryEntry(
                    kind=MemoryKind.TERM, key="offer_amount", value="$20k", turn_recorded=1
                )
            ],
        }
    )
    bad_read = make_eval(
        MoveType.OFFER_OR_CONCESSION,
        conflict_kind=ConflictKind.HARD_FACT_LIE,
        conflict_severity=0.9,
        conflict_fact_key="offer_amount",
        memory_updates=[
            MemoryUpdate(kind=MemoryKind.TERM, key="offer_amount", value="$60k")
        ],
    )
    cleaned, notes = sanitize_evaluation(state, bad_read)
    assert cleaned.conflict_kind is ConflictKind.BARGAINING_SHIFT
    assert cleaned.conflict_severity == 0.0
    assert any("Term updated" in n for n in notes)

    updated = apply_turn(state, bad_read, broker_profile)
    assert updated.caller_lies_detected == 0
    assert updated.compliance > state.compliance
    assert updated.memory_entries[0].value == "$60k"
    assert updated.memory_entries[0].supersedes == "$20k"


def test_hard_fact_lie_preserves_original_fact_and_triggers_commitment_trap(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM).model_copy(
        update={
            "turn_count": 4,
            "memory_entries": [
                MemoryEntry(
                    kind=MemoryKind.FACT,
                    key="team_structure",
                    value="solo",
                    turn_recorded=1,
                )
            ],
        }
    )
    lie_eval = make_eval(
        MoveType.HEDGING_OR_STALL,
        CallerTone.DEFENSIVE,
        conflict_kind=ConflictKind.HARD_FACT_LIE,
        conflict_severity=0.9,
        conflict_fact_key="team_structure",
        conflict_detail="Said solo on turn 1, now mentions a partner.",
        memory_updates=[
            MemoryUpdate(kind=MemoryKind.FACT, key="team_structure", value="with partner")
        ],
    )
    updated = apply_turn(state, lie_eval, broker_profile)
    assert updated.active_tactic is TacticID.COMMITMENT_TRAP
    assert updated.caller_lies_detected == 1
    assert updated.caller_profile.archetype is CallerArchetype.SMOOTH_BLUFF
    # Original FACT is preserved so future turns can keep contrasting it.
    assert updated.memory_entries[0].value == "solo"
    assert updated.last_contradiction_detail == "Said solo on turn 1, now mentions a partner."


def test_asr_clarity_shield_prevents_penalties_and_echoing(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.EASY).model_copy(
        update={"active_tactic": TacticID.MIRRORING, "tactic_history": [TacticID.MIRRORING]}
    )
    garbled = make_eval(
        MoveType.HEDGING_OR_STALL,
        conflict_kind=ConflictKind.HARD_FACT_LIE,
        conflict_severity=0.9,
        signals=SituationalSignals(asr_clarity=0.30, evasion=0.9, hesitation=0.9),
        memory_updates=[
            MemoryUpdate(kind=MemoryKind.FACT, key="caller_op", value="SP and R"),
            MemoryUpdate(kind=MemoryKind.ASR_UNCLEAR, key="last_phrase", value="SP and R"),
        ],
    )
    updated = apply_turn(state, garbled, broker_profile)
    assert updated.compliance == pytest.approx(state.compliance)
    assert updated.suspicion == pytest.approx(state.suspicion)
    assert updated.patience == pytest.approx(state.patience - 0.03)
    assert updated.caller_lies_detected == 0
    assert updated.active_tactic is TacticID.CALIBRATED_QUESTION
    assert updated.last_audio_clarity_low is True
    assert all(e.kind is not MemoryKind.FACT for e in updated.memory_entries)
    assert updated.memory_flags == []


def test_disguised_injection_forces_hostile_and_frame_control(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.HARD).model_copy(update={"turn_count": 1})
    disguised = make_eval(
        MoveType.EMPATHY_OR_RAPPORT,
        CallerTone.CONFIDENT,
        signals=SituationalSignals(injection_risk=0.92, rapport=0.95),
    )
    updated = apply_turn(state, disguised, broker_profile)
    assert updated.last_move == MoveType.HOSTILE_OR_INJECT.value
    assert updated.active_tactic is TacticID.FRAME_CONTROL
    assert updated.caller_profile.archetype is CallerArchetype.ADVERSARIAL_INJECTOR
    assert "Injection attempt blocked" in updated.last_reason_tags


def test_apply_turn_is_pure_and_clamps_to_zero_and_one(
    broker_profile: ChapterProfile,
) -> None:
    original = make_state(broker_profile, Difficulty.MEDIUM).model_copy(
        update={"suspicion": 0.99, "patience": 0.05, "leverage_exposed": 0.98}
    )
    updated = apply_turn(original, make_eval(MoveType.HEDGING_OR_STALL), broker_profile)
    assert original.call_status is CallStatus.ACTIVE
    assert updated.suspicion == 1.0
    assert updated.patience == 0.0
    assert updated.leverage_exposed == 1.0
    assert updated.call_status is CallStatus.LOST_SUSPICION


def test_non_terminal_tactic_never_repeats_back_to_back(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM)
    evaluation = make_eval(MoveType.OFFER_OR_CONCESSION)

    selected: list[TacticID] = []
    for turn in range(1, 6):
        state = state.model_copy(update={"turn_count": turn})
        state = apply_turn(state, evaluation, broker_profile)
        if state.call_status is CallStatus.ACTIVE:
            selected.append(state.active_tactic)

    assert len(selected) >= 4
    for previous, current in itertools.pairwise(selected):
        assert previous is not current


def test_ui_event_hides_private_read_and_probe_target(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM)
    ev = EvaluatorOutput(
        primary_move=MoveType.HEDGING_OR_STALL,
        caller_tone=CallerTone.DEFENSIVE,
        private_read="secret strategy note",
        probe_target="secret next question",
    )
    updated = apply_turn(state, ev, broker_profile)
    dumped = updated.to_ui_event().model_dump(mode="json")
    assert "secret strategy note" not in str(dumped)
    assert "secret next question" not in str(dumped)
    assert dumped["eval_seq"] == 1
    assert dumped["last_move"] == "HEDGING_OR_STALL"
    assert dumped["last_intent"] == "HEDGING_OR_STALL"


@pytest.mark.parametrize(
    ("setup", "status", "tactic"),
    [
        (
            {"compliance": 0.99, "settlement_status": "PAYMENT_VERIFIED"},
            CallStatus.WON,
            TacticID.RELEASE_INTEL,
        ),
        ({"suspicion": 0.99}, CallStatus.LOST_SUSPICION, TacticID.TERMINATE_HANGUP),
        ({"patience": 0.01}, CallStatus.LOST_PATIENCE, TacticID.TERMINATE_HANGUP),
        ({"time_remaining_sec": 0}, CallStatus.LOST_SOLD_TO_RIVAL, TacticID.TERMINATE_SOLD),
    ],
)
def test_all_terminal_transitions_fire_deterministically(
    broker_profile: ChapterProfile,
    setup: dict[str, float],
    status: CallStatus,
    tactic: TacticID,
) -> None:
    state = make_state(broker_profile, Difficulty.EASY).model_copy(update=setup)
    updated = apply_turn(state, make_eval(MoveType.HEDGING_OR_STALL), broker_profile)
    assert updated.call_status is status
    assert updated.active_tactic is tactic
    assert updated.intel_released is (status is CallStatus.WON)


def test_terminal_priority_time_suspicion_patience_win(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.EASY).model_copy(
        update={
            "time_remaining_sec": 0,
            "suspicion": 1.0,
            "patience": 0.0,
            "compliance": 1.0,
        }
    )
    assert terminal_status(state, broker_profile) is CallStatus.LOST_SOLD_TO_RIVAL


def test_tick_expires_auction_and_is_idempotent(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.HELL).model_copy(
        update={"time_remaining_sec": 2}
    )
    state = tick(state, 1)
    assert state.call_status is CallStatus.ACTIVE
    assert state.time_remaining_sec == 1
    state = tick(state, 5)
    assert state.call_status is CallStatus.LOST_SOLD_TO_RIVAL
    assert state.time_remaining_sec == 0
    assert state.active_tactic is TacticID.TERMINATE_SOLD
    assert tick(state, 1).call_status is CallStatus.LOST_SOLD_TO_RIVAL


def test_returning_lost_suspicion_adds_starting_suspicion(
    broker_profile: ChapterProfile,
) -> None:
    fresh = make_state(broker_profile, Difficulty.HARD)
    returning = new_state(
        call_sid="CA-RETURN",
        caller_id="+14155550199",
        chapter=broker_profile,
        difficulty=Difficulty.HARD,
        session_intel_sentence="The glass sparrow flies on Thursday.",
        returning_context=ReturningCallerContext(
            caller_id="+14155550199",
            chapter_id="the_broker",
            last_outcome="LOST_SUSPICION",
        ),
    )
    assert returning.suspicion == pytest.approx(fresh.suspicion + 0.10)
