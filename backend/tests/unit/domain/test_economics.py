"""Unit tests for VOI economics, ZOPA derivation, FX parsing, sanitizer, and prompt budget."""

from __future__ import annotations

from app.application.prompts.fast_prompt import build_fast_system_prompt
from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import (
    CallerTone,
    EvaluatorOutput,
    MemoryKind,
    MoveType,
    OfferExtraction,
    SituationalSignals,
)
from app.domain.models.state import (
    CallStatus,
    Difficulty,
    MemoryEntry,
    RelationshipStage,
    ReturningCallerContext,
    TacticID,
)
from app.domain.services.economics import (
    compute_deal_grade,
    derive_tier_economics,
    parse_spoken_usd,
    required_earnest_pct,
    rival_bid_band,
)
from app.domain.services.psych_engine import apply_turn, new_state
from app.domain.services.sanitizer import find_banned_phrases
from app.domain.services.story_validator import validate_generated_story


def test_meridian_clearing_voi_table(broker_profile: ChapterProfile) -> None:
    meridian = broker_profile.get_preset_story("meridian_clearing")
    assert meridian is not None and meridian.economics is not None

    easy = derive_tier_economics(meridian.economics, Difficulty.EASY)
    assert easy.market_clearing_price_usd == 400_000
    assert easy.broker_opening_ask_usd == 400_000
    assert easy.broker_walkaway_floor_usd == 260_000
    assert easy.rival_bid_start_usd == 180_000
    assert easy.rival_ceiling_usd == 250_000
    assert easy.caller_budget_cap_usd == 500_000

    med = derive_tier_economics(meridian.economics, Difficulty.MEDIUM)
    assert med.broker_opening_ask_usd == 480_000
    assert med.broker_walkaway_floor_usd == 320_000
    assert med.rival_bid_start_usd == 240_000
    assert med.rival_ceiling_usd == 310_000
    assert med.caller_budget_cap_usd == 460_000

    hard = derive_tier_economics(meridian.economics, Difficulty.HARD)
    assert hard.broker_opening_ask_usd == 540_000
    assert hard.broker_walkaway_floor_usd == 370_000
    assert hard.rival_bid_start_usd == 290_000
    assert hard.rival_ceiling_usd == 360_000
    assert hard.caller_budget_cap_usd == 430_000

    hell = derive_tier_economics(meridian.economics, Difficulty.HELL)
    assert hell.broker_opening_ask_usd == 580_000
    assert hell.broker_walkaway_floor_usd == 410_000
    assert hell.rival_bid_start_usd == 330_000
    assert hell.rival_ceiling_usd == 390_000
    assert hell.caller_budget_cap_usd == 420_000


def test_ghost_manifest_voi_table(broker_profile: ChapterProfile) -> None:
    ghost = broker_profile.get_preset_story("ghost_manifest")
    assert ghost is not None and ghost.economics is not None

    med = derive_tier_economics(ghost.economics, Difficulty.MEDIUM)
    assert med.market_clearing_price_usd == 180_000
    assert med.broker_opening_ask_usd == 215_000
    assert med.broker_walkaway_floor_usd == 145_000
    assert med.rival_bid_start_usd == 110_000
    assert med.rival_ceiling_usd == 140_000
    assert med.caller_budget_cap_usd == 205_000


def test_parse_spoken_usd_units_multipliers_and_asr_stutter() -> None:
    assert (
        parse_spoken_usd(
            OfferExtraction(amount_raw=420, unit="k", confidence=0.95)
        )
        == 420_000
    )
    assert (
        parse_spoken_usd(
            OfferExtraction(amount_raw=0.42, unit="m", confidence=0.95)
        )
        == 420_000
    )
    lakh_usd = parse_spoken_usd(
        OfferExtraction(amount_raw=4, unit="lakh", confidence=0.90)
    )
    assert lakh_usd is not None and 4_000 <= lakh_usd <= 6_000
    assert (
        parse_spoken_usd(
            OfferExtraction(multiplier_phrase="double", confidence=0.90),
            rival_bid_current_usd=240_000,
        )
        == 480_000
    )
    assert (
        parse_spoken_usd(
            OfferExtraction(
                amount_raw=20, unit="k", confidence=0.90, asr_ambiguous=True
            )
        )
        is None
    )


def test_earnest_pct_bounds_and_deal_grade() -> None:
    assert required_earnest_pct(RelationshipStage.INNER_CIRCLE, Difficulty.EASY) == 0.10
    assert required_earnest_pct(RelationshipStage.INNER_CIRCLE, Difficulty.HELL) == 0.30
    assert required_earnest_pct(RelationshipStage.BURNED, Difficulty.HELL) == 0.80

    assert compute_deal_grade(
        settled_price_usd=330_000,
        market_clearing_price_usd=400_000,
        caller_budget_cap_usd=460_000,
    ) == (28.3, "S")
    assert compute_deal_grade(
        settled_price_usd=390_000,
        market_clearing_price_usd=400_000,
        caller_budget_cap_usd=460_000,
    )[1] == "A"
    assert compute_deal_grade(
        settled_price_usd=420_000,
        market_clearing_price_usd=400_000,
        caller_budget_cap_usd=460_000,
    )[1] == "B"
    assert compute_deal_grade(
        settled_price_usd=450_000,
        market_clearing_price_usd=400_000,
        caller_budget_cap_usd=460_000,
    )[1] == "C"


def test_cheap_talk_bluff_over_budget_and_two_pillar_win_gate(
    broker_profile: ChapterProfile,
) -> None:
    state = new_state(
        call_sid="CA-DEAL",
        caller_id="caller-deal",
        chapter=broker_profile,
        difficulty=Difficulty.MEDIUM,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )
    # 1. Cheap-talk payment claim keeps UNFUNDED locked and raises suspicion
    bluff = EvaluatorOutput(
        primary_move=MoveType.HEDGING_OR_STALL,
        caller_tone=CallerTone.CONFIDENT,
        claimed_payment_sent=True,
        signals=SituationalSignals(asr_clarity=0.95),
    )
    after_bluff = apply_turn(state, bluff, broker_profile)
    assert after_bluff.settlement_status == "UNFUNDED"
    assert after_bluff.bluff_paid_count == 1
    assert after_bluff.suspicion > state.suspicion

    # 2. Over-budget $50M wire is rejected and flagged
    fantasy = EvaluatorOutput(
        primary_move=MoveType.OFFER_OR_CONCESSION,
        caller_tone=CallerTone.CONFIDENT,
        offer_extraction=OfferExtraction(amount_raw=50, unit="m", confidence=0.95),
        signals=SituationalSignals(asr_clarity=0.95),
    )
    after_fantasy = apply_turn(after_bluff, fantasy, broker_profile)
    assert after_fantasy.budget_exceeded_flag is True
    assert after_fantasy.committed_offer_usd == 0

    # 3. Valid offer agrees terms; high compliance without verified payment holds at FINAL_TEST
    valid = EvaluatorOutput(
        primary_move=MoveType.LEVERAGE_PLAY,
        caller_tone=CallerTone.CALM,
        offer_extraction=OfferExtraction(amount_raw=340, unit="k", confidence=0.95),
        signals=SituationalSignals(move_strength=0.9, credibility=0.9, asr_clarity=0.95),
    )
    high_trust = after_fantasy.model_copy(update={"compliance": 0.90})
    held = apply_turn(high_trust, valid, broker_profile)
    assert held.call_status is CallStatus.ACTIVE
    assert held.active_tactic is TacticID.FINAL_TEST
    assert held.settlement_status == "TERMS_AGREED"
    assert held.intel_released is False

    # 4. UIEvent never leaks walkaway floor, rival ceiling, or escrow_pin
    staged = held.model_copy(update={"settlement_status": "ESCROW_STAGED", "escrow_pin": "4829"})
    dumped = staged.to_ui_event().model_dump(mode="json")
    assert "broker_walkaway_floor_usd" not in dumped
    assert "rival_ceiling_usd" not in dumped
    assert "escrow_pin" not in dumped
    assert "4829" not in str(dumped)
    assert dumped["rival_bid_band"] == rival_bid_band(staged.rival_bid_current_usd)

    # 5. Spoken matching PIN verifies payment and closes the deal
    pin_eval = EvaluatorOutput(
        primary_move=MoveType.CLARIFICATION,
        caller_tone=CallerTone.CALM,
        escrow_pin_spoken="4829",
        signals=SituationalSignals(asr_clarity=0.95),
    )
    won = apply_turn(staged, pin_eval, broker_profile)
    assert won.call_status is CallStatus.WON
    assert won.settlement_status == "SETTLED"
    assert won.intel_released is True
    assert won.deal_grade == "S"


def test_contraction_aware_banned_phrases() -> None:
    hits = find_banned_phrases("Talk's cheap around here.", ["talk is cheap", "pal"])
    assert hits == ["talk is cheap"]
    assert find_banned_phrases("Fair enough, send the hold.", ["talk is cheap"]) == []


def test_custom_story_ignores_llm_smuggled_prices(
    broker_profile: ChapterProfile,
) -> None:
    payload = {
        "title": "Rigged Bout",
        "stakes_tier": "LOCAL",
        "exposure_usd": 999999999999,
        "brief": {
            "case_code": "FILE 22 // BOUT",
            "hook": "A fixed fight payout went missing before dawn.",
            "player_role": "Promoter counsel.",
            "situation": "The athletic board audits the gate at six.",
            "objective": "Pull the escrow drop location before sunrise.",
            "rival_threat": "The syndicate cleaner on line two.",
        },
        "lead": {
            "sentence": "The payout ledger sits inside locker seven beneath the west bleachers.",
            "verdict_code": "RECOVERY // LOCKER 07",
            "epilogue": "Counsel recovers the payout slip before the commission opens.",
            "consequence_stamp": "LEDGER RECOVERED",
            "next_hook": "Two judges still carry clean books.",
        },
    }
    pack = validate_generated_story(
        payload,
        chapter=broker_profile,
        story_id="dyn_test000001",
        prompt_seed="Rigged harbor boxing payout",
    )
    assert pack.economics is not None
    assert pack.economics.exposure_usd == 500_000


def test_fast_prompt_stays_under_450_words_with_deal_block(
    broker_profile: ChapterProfile,
) -> None:
    ctx = ReturningCallerContext(
        caller_id="caller-budget",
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
        call_sid="CA-WORD-BUDGET-DEAL",
        caller_id="caller-budget",
        chapter=broker_profile,
        difficulty=Difficulty.HELL,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
        returning_context=ctx,
    ).model_copy(
        update={
            "turn_count": 4,
            "last_name_used_turn": 3,
            "callback_recency": "immediate",
            "callback_probe_kind": "verified_followup",
            "last_private_read": "Testing whether line two matched their escrow figure.",
            "last_probe_target": "Push for the concrete escrow hold amount.",
            "last_conflict_detail": "Claimed solo earlier, now mentions a partner.",
            "bluff_paid_count": 1,
            "memory_entries": [
                MemoryEntry(
                    kind=MemoryKind.FACT,
                    key="team_structure",
                    value="solo",
                    confidence=0.9,
                    turn_recorded=1,
                )
            ],
        }
    )
    prompt = build_fast_system_prompt(state, broker_profile, caller_memory=ctx)
    assert "DEAL (authoritative):" in prompt
    assert "Do not say their name this turn." in prompt
    assert "budget" not in prompt.lower()
    assert state.session_intel_sentence not in prompt
    assert len(prompt.split()) < 450
