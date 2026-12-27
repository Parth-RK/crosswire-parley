"""Pure-domain VOI pricing, ZOPA derivation, FX normalization, and escrow math."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Literal

from app.domain.models.chapter import StoryEconomics
from app.domain.models.evaluation import OfferExtraction
from app.domain.models.state import Difficulty, RelationshipStage

StakesTier = Literal["LOCAL", "CORPORATE", "INSTITUTIONAL", "SOVEREIGN"]

# Static reference FX rates -> USD (anchored offline for determinism).
FX_TO_USD: dict[str, float] = {
    "none": 1.0,
    "usd": 1.0,
    "k": 1_000.0,
    "m": 1_000_000.0,
    "lakh": 100_000.0 / 84.0,
    "crore": 10_000_000.0 / 84.0,
    "eur": 1.09,
    "gbp": 1.27,
    "inr": 1.0 / 84.0,
}

# Python-enforced exposure brackets for custom stories (LLM picks enum only).
CUSTOM_STAKES_EXPOSURE_USD: dict[StakesTier, int] = {
    "LOCAL": 500_000,
    "CORPORATE": 5_000_000,
    "INSTITUTIONAL": 12_000_000,
    "SOVEREIGN": 25_000_000,
}

# (ask_mult, floor_mult, rival_start_mult, rival_ceil_mult, budget_mult)
_TIER_RATIOS: dict[Difficulty, tuple[float, float, float, float, float]] = {
    Difficulty.EASY: (1.00, 0.65, 0.45, 0.62, 1.25),
    Difficulty.MEDIUM: (1.20, 0.80, 0.60, 0.78, 1.15),
    Difficulty.HARD: (1.35, 0.92, 0.72, 0.90, 1.08),
    Difficulty.HELL: (1.45, 1.02, 0.82, 0.98, 1.05),
}

# Required earnest tranche % by (RelationshipStage, Difficulty).
_EARNEST_PCT_TABLE: dict[RelationshipStage, dict[Difficulty, float]] = {
    RelationshipStage.BURNED: {
        Difficulty.EASY: 0.50,
        Difficulty.MEDIUM: 0.60,
        Difficulty.HARD: 0.70,
        Difficulty.HELL: 0.80,
    },
    RelationshipStage.SUSPECT: {
        Difficulty.EASY: 0.35,
        Difficulty.MEDIUM: 0.45,
        Difficulty.HARD: 0.55,
        Difficulty.HELL: 0.65,
    },
    RelationshipStage.STRANGER: {
        Difficulty.EASY: 0.25,
        Difficulty.MEDIUM: 0.35,
        Difficulty.HARD: 0.40,
        Difficulty.HELL: 0.50,
    },
    RelationshipStage.FAMILIAR: {
        Difficulty.EASY: 0.20,
        Difficulty.MEDIUM: 0.30,
        Difficulty.HARD: 0.35,
        Difficulty.HELL: 0.45,
    },
    RelationshipStage.TRUSTED: {
        Difficulty.EASY: 0.15,
        Difficulty.MEDIUM: 0.20,
        Difficulty.HARD: 0.25,
        Difficulty.HELL: 0.35,
    },
    RelationshipStage.INNER_CIRCLE: {
        Difficulty.EASY: 0.10,
        Difficulty.MEDIUM: 0.15,
        Difficulty.HARD: 0.20,
        Difficulty.HELL: 0.30,
    },
}

MAX_LEVERAGE_DISCOUNT = 0.15
MIN_EARNEST_PCT = 0.10
MIN_HELL_EARNEST_PCT = 0.30


@dataclass(frozen=True, slots=True)
class TierEconomics:
    """Resolved per-call VOI pricing and ZOPA bounds."""

    market_clearing_price_usd: int
    broker_opening_ask_usd: int
    broker_walkaway_floor_usd: int
    rival_bid_start_usd: int
    rival_ceiling_usd: int
    caller_budget_cap_usd: int


def round_speech(amount_usd: float) -> int:
    """Round a USD figure cleanly for ElevenLabs voice output and UI display."""
    if amount_usd <= 0:
        return 0
    if amount_usd >= 250_000:
        step = 10_000
    elif amount_usd >= 25_000:
        step = 5_000
    else:
        step = 1_000
    rounded = int(((amount_usd + step / 2.0) // step) * step)
    return max(step, rounded)


def format_usd_short(amount_usd: int) -> str:
    """Compact human-readable USD label (e.g. ``$480k``, ``$1.2m``)."""
    if amount_usd <= 0:
        return "$0"
    if amount_usd >= 1_000_000:
        millions = amount_usd / 1_000_000.0
        text = f"{millions:.1f}".rstrip("0").rstrip(".")
        return f"${text}m"
    if amount_usd >= 1_000:
        return f"${round(amount_usd / 1_000)}k"
    return f"${amount_usd}"


def default_economics_for_stakes(stakes_tier: StakesTier = "CORPORATE") -> StoryEconomics:
    """Derive safe Python-owned StoryEconomics from a categorical stakes bracket."""
    exposure = CUSTOM_STAKES_EXPOSURE_USD.get(stakes_tier, CUSTOM_STAKES_EXPOSURE_USD["CORPORATE"])
    return StoryEconomics(
        currency="USD",
        exposure_usd=exposure,
        lead_scope_share=0.35,
        p_actionable=0.55,
        net_recovery_factor=0.85,
        broker_fee_rate=0.17,
        basis_note=f"custom {stakes_tier.lower()} bracket",
    )


def compute_market_clearing_price(economics: StoryEconomics) -> int:
    """VOI formula: round_speech(EVSI_lead * broker_fee_rate)."""
    evsi = (
        economics.exposure_usd
        * economics.lead_scope_share
        * economics.p_actionable
        * economics.net_recovery_factor
    )
    return round_speech(evsi * economics.broker_fee_rate)


def derive_tier_economics(
    economics: StoryEconomics | None, difficulty: Difficulty
) -> TierEconomics:
    """Derive ask, walkaway floor, rival band/ceiling, and caller budget cap."""
    resolved = economics or default_economics_for_stakes("CORPORATE")
    market = compute_market_clearing_price(resolved)
    ask_m, floor_m, rival_0_m, rival_max_m, budget_m = _TIER_RATIOS[difficulty]
    return TierEconomics(
        market_clearing_price_usd=market,
        broker_opening_ask_usd=round_speech(market * ask_m),
        broker_walkaway_floor_usd=round_speech(market * floor_m),
        rival_bid_start_usd=round_speech(market * rival_0_m),
        rival_ceiling_usd=round_speech(market * rival_max_m),
        caller_budget_cap_usd=round_speech(market * budget_m),
    )


def required_earnest_pct(stage: RelationshipStage, difficulty: Difficulty) -> float:
    """Return upfront escrow earnest ratio bounded so HELL >= 30% and all >= 10%."""
    base = _EARNEST_PCT_TABLE.get(stage, _EARNEST_PCT_TABLE[RelationshipStage.STRANGER]).get(
        difficulty, 0.35
    )
    floor = MIN_HELL_EARNEST_PCT if difficulty is Difficulty.HELL else MIN_EARNEST_PCT
    return max(floor, min(0.85, base))


def compute_effective_floor(walkaway_floor_usd: int, leverage_discount_pct: float) -> int:
    """Apply bounded non-cash leverage discount (0%..15%) to the walkaway floor."""
    clamped = max(0.0, min(MAX_LEVERAGE_DISCOUNT, leverage_discount_pct))
    return round_speech(walkaway_floor_usd * (1.0 - clamped))


def compute_required_earnest_usd(committed_offer_usd: int, earnest_pct: float) -> int:
    """Compute required upfront escrow amount rounded to nearest $1k."""
    if committed_offer_usd <= 0:
        return 0
    raw = committed_offer_usd * max(MIN_EARNEST_PCT, min(0.85, earnest_pct))
    return max(1_000, int(round(raw / 1_000.0) * 1_000))


def rival_bid_band(rival_bid_current_usd: int) -> str:
    """Expose only a noisy +/-10% band so rival_ceiling never leaks."""
    if rival_bid_current_usd <= 0:
        return "$0"
    low = round_speech(rival_bid_current_usd * 0.90)
    high = round_speech(rival_bid_current_usd * 1.10)
    if high <= low:
        return format_usd_short(low)
    return f"{format_usd_short(low)}–{format_usd_short(high)}"


def parse_spoken_usd(
    extraction: OfferExtraction,
    *,
    rival_bid_current_usd: int = 0,
    broker_current_ask_usd: int = 0,
) -> int | None:
    """Convert structured OfferExtraction into a normalized USD offer (or None)."""
    if extraction.asr_ambiguous or extraction.confidence < 0.45:
        return None

    if extraction.amount_raw is not None and extraction.amount_raw > 0:
        factor = FX_TO_USD.get(extraction.unit, 1.0)
        usd = extraction.amount_raw * factor
        if usd < 500:
            return None
        return max(1_000, int(round(usd / 1_000.0) * 1_000))

    phrase = extraction.multiplier_phrase
    if phrase == "match" and rival_bid_current_usd > 0:
        return round_speech(rival_bid_current_usd)
    if phrase == "double" and rival_bid_current_usd > 0:
        return round_speech(rival_bid_current_usd * 2.0)
    if phrase == "triple" and rival_bid_current_usd > 0:
        return round_speech(rival_bid_current_usd * 3.0)
    if phrase == "split" and rival_bid_current_usd > 0 and broker_current_ask_usd > 0:
        return round_speech((rival_bid_current_usd + broker_current_ask_usd) / 2.0)

    return None


def mint_escrow_credentials() -> tuple[str, str]:
    """Mint an opaque short reference (UETR-XXXX) and 4-digit release PIN."""
    ref_suffix = secrets.token_hex(2).upper()
    pin = f"{secrets.randbelow(9000) + 1000}"
    return f"UETR-{ref_suffix}", pin


def compute_deal_grade(
    *,
    settled_price_usd: int,
    market_clearing_price_usd: int,
    caller_budget_cap_usd: int,
) -> tuple[float | None, Literal["S", "A", "B", "C"] | None]:
    """Compute post-win budget savings % and deterministic S/A/B/C grade."""
    if settled_price_usd <= 0 or market_clearing_price_usd <= 0 or caller_budget_cap_usd <= 0:
        return None, None
    efficiency = round(
        ((caller_budget_cap_usd - settled_price_usd) / caller_budget_cap_usd) * 100.0,
        1,
    )
    ratio = settled_price_usd / market_clearing_price_usd
    if ratio <= 0.85:
        grade: Literal["S", "A", "B", "C"] = "S"
    elif ratio <= 0.98:
        grade = "A"
    elif ratio <= 1.08:
        grade = "B"
    else:
        grade = "C"
    return efficiency, grade
