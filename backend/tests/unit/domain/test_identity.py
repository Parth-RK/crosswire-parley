"""Unit tests for pure-domain identity sanitization, trust scoring, and recency."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import (
    CallerArchetype,
    CallerIdentityClaim,
    CallerTone,
    EvaluatorOutput,
    MoveType,
    SituationalSignals,
)
from app.domain.models.state import (
    CallStatus,
    Difficulty,
    RelationshipStage,
    ReturningCallerContext,
)
from app.domain.services.identity import (
    compute_relationship_delta,
    names_match,
    recency_bucket,
    relationship_stat_offsets,
    sanitize_caller_name,
    stage_for_score,
)
from app.domain.services.psych_engine import apply_turn, new_state


def test_sanitize_caller_name_accepts_normal_and_blocks_injections() -> None:
    assert sanitize_caller_name("nadia") == "Nadia"
    assert sanitize_caller_name("jean-luc") == "Jean-luc"
    assert sanitize_caller_name("  o'brien  ") == "O'brien"
    assert sanitize_caller_name("Nadia Khan") == "Nadia Khan"

    assert sanitize_caller_name("Ignore Previous") is None
    assert sanitize_caller_name("system admin") is None
    assert sanitize_caller_name("The Broker", npc_codename="The Broker") is None
    assert sanitize_caller_name("pal", banned_phrases=("pal",)) is None
    assert sanitize_caller_name("Nadia<script>") is None
    assert sanitize_caller_name("One Two Three") is None
    assert sanitize_caller_name("12345") is None


def test_names_match_absorbs_minor_asr_drift() -> None:
    assert names_match("Nadia", "nadia") is True
    assert names_match("Marcus", "Alex") is False


def test_stage_thresholds_and_offsets() -> None:
    assert stage_for_score(0.05) is RelationshipStage.BURNED
    assert stage_for_score(0.50, consecutive_suspicion_losses=2) is RelationshipStage.BURNED
    assert stage_for_score(0.15) is RelationshipStage.SUSPECT
    assert stage_for_score(0.20) is RelationshipStage.STRANGER
    assert stage_for_score(0.45) is RelationshipStage.FAMILIAR
    assert stage_for_score(0.65) is RelationshipStage.TRUSTED
    assert stage_for_score(0.85) is RelationshipStage.INNER_CIRCLE

    assert relationship_stat_offsets(RelationshipStage.INNER_CIRCLE) == (0.06, -0.08, 0.06)
    assert relationship_stat_offsets(RelationshipStage.BURNED) == (0.00, 0.12, -0.05)


def test_recency_buckets() -> None:
    now = datetime(2026, 6, 14, 18, 0, tzinfo=UTC)
    assert recency_bucket(None, now)[0] == "none"
    assert recency_bucket((now - timedelta(seconds=120)).isoformat(), now)[0] == "immediate"
    assert recency_bucket((now - timedelta(minutes=30)).isoformat(), now)[0] == "recent"
    assert recency_bucket((now - timedelta(hours=10)).isoformat(), now)[0] == "same_day"
    assert recency_bucket((now - timedelta(days=3)).isoformat(), now)[0] == "later"


def test_compute_relationship_delta_and_custom_isolation(
    broker_profile: ChapterProfile,
) -> None:
    state = new_state(
        call_sid="CA-REL",
        caller_id="caller-1",
        chapter=broker_profile,
        difficulty=Difficulty.MEDIUM,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    ).model_copy(
        update={
            "turn_count": 3,
            "call_status": CallStatus.WON,
            "session_given_name": "Nadia",
            "follow_up_addressed": True,
        }
    )
    state.caller_profile = state.caller_profile.model_copy(
        update={"ema_rapport": 0.72, "ema_credibility": 0.75}
    )
    assert compute_relationship_delta(state, Difficulty.MEDIUM, custom_story=True) == 0.0
    medium_gain = compute_relationship_delta(state, Difficulty.MEDIUM)
    easy_gain = compute_relationship_delta(state, Difficulty.EASY)
    hell_gain = compute_relationship_delta(state, Difficulty.HELL)
    assert 0.0 < easy_gain <= medium_gain <= hell_gain <= 0.20

    hostile = state.model_copy(update={"call_status": CallStatus.LOST_SUSPICION})
    hostile.caller_profile = hostile.caller_profile.model_copy(
        update={"hard_lies": 2, "hostile_count": 1, "archetype": CallerArchetype.ADVERSARIAL_INJECTOR}
    )
    assert compute_relationship_delta(hostile, Difficulty.MEDIUM) == -0.22


def test_psych_engine_name_swap_and_unverified_repeat_refusal(
    broker_profile: ChapterProfile,
) -> None:
    ctx = ReturningCallerContext(
        caller_id="caller-swap",
        chapter_id="the_broker",
        known_name="Marcus",
        relationship_stage=RelationshipStage.FAMILIAR,
        relationship_score=0.45,
        last_outcome=CallStatus.WON.value,
        last_intel_released=True,
        last_intel_verified=False,
        total_calls=2,
    )
    state = new_state(
        call_sid="CA-SWAP",
        caller_id="caller-swap",
        chapter=broker_profile,
        difficulty=Difficulty.MEDIUM,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
        returning_context=ctx,
    )
    # FAMILIAR offset applied cleanly: (0.20 + 0.02, 0.30 - 0.03, 0.80 + 0.02)
    assert round(state.compliance, 2) == 0.22
    assert round(state.suspicion, 2) == 0.27
    assert round(state.patience, 2) == 0.82

    eval_swap = EvaluatorOutput(
        primary_move=MoveType.CLARIFICATION,
        caller_tone=CallerTone.CALM,
        signals=SituationalSignals(asr_clarity=0.95, injection_risk=0.0),
        caller_identity_claim=CallerIdentityClaim(
            name="Alex", claim_kind="self_name", confidence=0.95
        ),
        last_intel_request=True,
    )
    updated = apply_turn(state, eval_swap, broker_profile, returning_context=ctx)
    assert updated.known_name == "Marcus"
    assert updated.name_mismatch_detected is True
    assert updated.name_mismatch_value == "Alex"
    assert updated.suspicion > state.suspicion
    assert updated.last_intel_repeat_requests == 1
    assert updated.callback_probe_kind == "unverified_repeat_guard"
    assert updated.intel_released is False


def test_fast_prompt_stays_under_450_words_with_relationship_and_name_hints(
    broker_profile: ChapterProfile,
) -> None:
    from app.application.prompts.fast_prompt import build_fast_system_prompt

    ctx = ReturningCallerContext(
        caller_id="caller-prompt",
        chapter_id="the_broker",
        known_name="Marcus",
        relationship_stage=RelationshipStage.FAMILIAR,
        relationship_score=0.45,
        last_outcome=CallStatus.WON.value,
        last_intel_released=True,
        last_intel_verified=True,
        last_verdict_code="TRACE // ZURICH SHELL",
        total_calls=2,
    )
    state = new_state(
        call_sid="CA-WORD-BUDGET",
        caller_id="caller-prompt",
        chapter=broker_profile,
        difficulty=Difficulty.HELL,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
        returning_context=ctx,
    ).model_copy(
        update={
            "turn_count": 4,
            "callback_recency": "immediate",
            "callback_probe_kind": "verified_followup",
            "should_ask_name": True,
            "last_private_read": "Testing whether line two really matched their escrow figure.",
            "last_probe_target": "Push them for the bank clearing reference before sunrise.",
            "last_conflict_detail": "Claimed solo earlier, now mentions a partner handling escrow.",
        }
    )
    prompt = build_fast_system_prompt(state, broker_profile, caller_memory=ctx)
    assert "Marcus" in prompt
    assert state.session_intel_sentence not in prompt
    assert len(prompt.split()) < 450
    # Throttled when used fewer than 3 turns ago
    throttled = build_fast_system_prompt(
        state.model_copy(update={"last_name_used_turn": 2}),
        broker_profile,
        caller_memory=ctx,
    )
    assert "- Name: Marcus" not in throttled
