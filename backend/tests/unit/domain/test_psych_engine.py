"""T1-MATH-01/02, T1-TRAP-01, T1-LOOP-01, T1-TERM-01 + architecture boundary checks."""

from __future__ import annotations

import ast
import itertools
from pathlib import Path

import pytest

from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import CallerIntent, CallerTone, EvaluatorOutput
from app.domain.models.state import (
    CallStatus,
    Difficulty,
    ReturningCallerContext,
    StateVector,
    TacticID,
)
from app.domain.services.psych_engine import (
    apply_turn,
    calculate_deltas,
    new_state,
    terminal_status,
    tick,
)

SRC_APP = Path(__file__).resolve().parents[3] / "src" / "app"
FORBIDDEN_CORE_DEPS = {"fastapi", "twilio", "litellm", "aiosqlite", "starlette"}


def make_eval(
    intent: CallerIntent = CallerIntent.CONCRETE_OFFER,
    tone: CallerTone = CallerTone.CALM,
    *,
    contradiction: bool = False,
    flags: list[str] | None = None,
) -> EvaluatorOutput:
    return EvaluatorOutput(
        caller_intent=intent,
        caller_tone=tone,
        contradiction_detected=contradiction,
        new_memory_flags=flags or [],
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


def test_exact_deltas_apply_multipliers_and_decay(
    broker_profile: ChapterProfile,
) -> None:
    easy = calculate_deltas(
        make_eval(CallerIntent.STRONG_LEVERAGE),
        broker_profile.difficulty_config(Difficulty.EASY),
    )
    assert easy.compliance == pytest.approx(0.28)
    assert easy.suspicion == pytest.approx(-0.10)
    assert easy.patience == pytest.approx(0.05)
    assert easy.leverage_exposed == pytest.approx(-0.05)

    medium = calculate_deltas(
        make_eval(CallerIntent.VAGUE_OR_STALL),
        broker_profile.difficulty_config(Difficulty.MEDIUM),
    )
    assert medium.compliance == pytest.approx(-0.05)
    assert medium.suspicion == pytest.approx(0.10)
    assert medium.patience == pytest.approx(-0.17)
    assert medium.leverage_exposed == pytest.approx(0.05)

    hell = calculate_deltas(
        make_eval(CallerIntent.HOSTILE_OR_INJECT),
        broker_profile.difficulty_config(Difficulty.HELL),
    )
    assert hell.compliance == pytest.approx(-0.15)
    assert hell.suspicion == pytest.approx(0.375)
    assert hell.patience == pytest.approx(-0.30)
    assert hell.leverage_exposed == pytest.approx(0.00)


def test_apply_turn_is_pure_and_clamps_to_zero_and_one(
    broker_profile: ChapterProfile,
) -> None:
    original = make_state(broker_profile, Difficulty.MEDIUM).model_copy(
        update={"suspicion": 0.99, "patience": 0.05, "leverage_exposed": 0.98}
    )

    updated = apply_turn(
        original, make_eval(CallerIntent.VAGUE_OR_STALL), broker_profile
    )
    assert original.call_status is CallStatus.ACTIVE  # pure: input unmutated
    assert updated.suspicion == 1.0
    assert updated.patience == 0.0
    assert updated.leverage_exposed == 1.0
    assert updated.call_status is CallStatus.LOST_SUSPICION


def test_contradiction_trap_applies_exact_bonus_and_tactic(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM)
    evaluation = make_eval(
        CallerIntent.VAGUE_OR_STALL,
        contradiction=True,
        flags=["claimed_solo_operator"],
    )
    delta = calculate_deltas(
        evaluation, broker_profile.difficulty_config(Difficulty.MEDIUM)
    )

    assert delta.compliance == pytest.approx(-0.25)
    assert delta.suspicion == pytest.approx(0.40)
    assert delta.patience == pytest.approx(-0.32)
    assert delta.leverage_exposed == pytest.approx(0.15)

    updated = apply_turn(state, evaluation, broker_profile)
    assert updated.active_tactic is TacticID.COMMITMENT_TRAP
    assert updated.compliance == pytest.approx(0.0)
    assert updated.suspicion == pytest.approx(0.70)
    assert updated.patience == pytest.approx(0.48)
    assert updated.leverage_exposed == pytest.approx(0.15)
    assert updated.caller_lies_detected == 1
    assert updated.memory_flags == ["claimed_solo_operator"]


def test_non_terminal_tactic_never_repeats_back_to_back(
    broker_profile: ChapterProfile,
) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM)
    evaluation = make_eval(CallerIntent.CONCRETE_OFFER)

    selected: list[TacticID] = []
    for turn in range(1, 5):
        state = state.model_copy(update={"turn_count": turn})
        state = apply_turn(state, evaluation, broker_profile)
        if state.call_status is CallStatus.ACTIVE:
            selected.append(state.active_tactic)

    assert len(selected) >= 3
    for previous, current in itertools.pairwise(selected):
        assert previous is not current


def test_reactive_priority_tree_order(broker_profile: ChapterProfile) -> None:
    state = make_state(broker_profile, Difficulty.MEDIUM).model_copy(
        update={"turn_count": 1}
    )
    trap = apply_turn(
        state,
        make_eval(
            CallerIntent.HOSTILE_OR_INJECT,
            contradiction=True,
            flags=["claimed_solo_operator"],
        ),
        broker_profile,
    )
    assert trap.active_tactic is TacticID.COMMITMENT_TRAP

    frame = make_state(broker_profile, Difficulty.HARD).model_copy(
        update={"turn_count": 1}
    )
    assert (
        apply_turn(
            frame, make_eval(CallerIntent.HOSTILE_OR_INJECT), broker_profile
        ).active_tactic
        is TacticID.FRAME_CONTROL
    )


@pytest.mark.parametrize(
    ("setup", "status", "tactic"),
    [
        ({"compliance": 0.99}, CallStatus.WON, TacticID.RELEASE_INTEL),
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
    updated = apply_turn(state, make_eval(CallerIntent.VAGUE_OR_STALL), broker_profile)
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

    again = tick(state, 1)
    assert again.call_status is CallStatus.LOST_SOLD_TO_RIVAL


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
