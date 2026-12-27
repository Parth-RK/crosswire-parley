"""Artifact text normalizer, rapidfuzz verifier (>= 85%), and Dossier builder."""

from __future__ import annotations

import random
import re
from typing import Any

from rapidfuzz import fuzz

from app.domain.models.chapter import ChapterProfile, IntelLead, StoryPack
from app.domain.models.dossier import PsychologicalDossier, VerificationResult
from app.domain.models.state import TERMINAL_TACTICS
from app.domain.services.economics import compute_deal_grade

DEFAULT_MATCH_THRESHOLD = 85.0
NEXT_TIER = {"EASY": "MEDIUM", "MEDIUM": "HARD", "HARD": "HELL", "HELL": "HELL"}

_ONES = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = (
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
)


def number_to_words(value: int) -> str:
    """Convert an integer into lowercase spoken English (0 to 999,999,999)."""
    if value < 0:
        return "minus " + number_to_words(-value)
    if value < 20:
        return _ONES[value]
    if value < 100:
        tens, ones = divmod(value, 10)
        return _TENS[tens] + (f" {_ONES[ones]}" if ones else "")
    if value < 1_000:
        hundreds, rest = divmod(value, 100)
        return _ONES[hundreds] + " hundred" + (
            f" {number_to_words(rest)}" if rest else ""
        )
    if value < 1_000_000:
        thousands, rest = divmod(value, 1_000)
        return number_to_words(thousands) + " thousand" + (
            f" {number_to_words(rest)}" if rest else ""
        )
    millions, rest = divmod(value, 1_000_000)
    return number_to_words(millions) + " million" + (
        f" {number_to_words(rest)}" if rest else ""
    )


def normalize_intel(text: str) -> str:
    """Lowercase, spell out digits, strip punctuation, collapse whitespace."""
    normalized = text.lower().strip()
    normalized = normalized.replace("&", " and ")
    normalized = re.sub(
        r"\b\d+\b", lambda m: number_to_words(int(m.group(0))), normalized
    )
    normalized = normalized.replace("'", "").replace("’", "")
    normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def verify_artifact(
    submitted_text: str,
    expected_sentence: str,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> VerificationResult:
    """Fuzzy-compare a caller submission against the session's artifact sentence."""
    submitted = normalize_intel(submitted_text)
    expected = normalize_intel(expected_sentence)
    similarity = (
        float(fuzz.ratio(submitted, expected)) if submitted and expected else 0.0
    )
    return VerificationResult(
        verified=similarity >= threshold,
        similarity=round(similarity, 1),
        normalized_submitted=submitted,
        normalized_expected=expected,
    )


def pick_lead(
    chapter: ChapterProfile,
    rng: random.Random | None = None,
    story: StoryPack | None = None,
) -> IntelLead | None:
    """Choose one session-bound lead object from the active story or chapter."""
    pool = story.leads if story is not None else chapter.leads
    if not pool:
        return None
    chooser = rng.choice if rng is not None else random.choice
    return chooser(pool)


def pick_artifact(
    chapter: ChapterProfile,
    rng: random.Random | None = None,
    story: StoryPack | None = None,
) -> str:
    """Choose one session-bound artifact sentence from the active story pool."""
    lead = pick_lead(chapter, rng, story=story)
    if lead is not None:
        return lead.sentence
    chooser = rng.choice if rng is not None else random.choice
    return chooser(chapter.artifacts)


def _unique(values: list[Any]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        text = str(value)
        if text and text not in seen:
            seen.add(text)
            ordered.append(text)
    return ordered


def _top_vulnerability(state: dict[str, Any]) -> str:
    leverage = float(state.get("leverage_exposed", 0.0) or 0.0)
    suspicion = float(state.get("suspicion", 0.0) or 0.0)
    patience = float(state.get("patience", 1.0) or 1.0)

    if leverage >= 0.50 and leverage >= suspicion:
        return "leverage_exposed"
    if suspicion >= 0.50:
        return "suspicion"
    if patience <= 0.35:
        return "patience"
    return "none"


def build_dossier(
    *,
    chapter_id: str,
    difficulty: str,
    duration_sec: int,
    call_status: str,
    final_state: dict[str, Any],
    lead: IntelLead | None = None,
    chapter: ChapterProfile | None = None,
    story: StoryPack | None = None,
) -> PsychologicalDossier:
    """Assemble the post-call report card from the persisted final state."""
    terminal_values = {tactic.value for tactic in TERMINAL_TACTICS}
    tactics = _unique(
        [
            tactic
            for tactic in final_state.get("tactic_history", [])
            if str(tactic) not in terminal_values
        ]
    )
    active_story = story or (chapter.default_story() if chapter is not None else None)
    case_code = (
        active_story.brief.case_code
        if active_story is not None
        else (chapter.story.case_code if chapter and chapter.story else "")
    )
    settled_price_raw = final_state.get("committed_offer_usd") or final_state.get(
        "quoted_offer_usd"
    )
    market_raw = final_state.get("market_clearing_price_usd")
    budget_raw = final_state.get("caller_budget_cap_usd")
    settled_price = int(settled_price_raw) if isinstance(settled_price_raw, (int, float)) and settled_price_raw > 0 else 0
    market_price = int(market_raw) if isinstance(market_raw, (int, float)) and market_raw > 0 else 0
    budget_cap = int(budget_raw) if isinstance(budget_raw, (int, float)) and budget_raw > 0 else 0
    eff_pct, grade = compute_deal_grade(
        settled_price_usd=settled_price,
        market_clearing_price_usd=market_price,
        caller_budget_cap_usd=budget_cap,
    )
    return PsychologicalDossier(
        chapter_id=chapter_id,
        difficulty=difficulty,
        duration_sec=duration_sec,
        tactics_survived=tactics,
        top_vulnerability=_top_vulnerability(final_state),
        next_tier=NEXT_TIER.get(difficulty, "HELL"),
        call_status=call_status,
        case_code=case_code,
        verdict_code=lead.verdict_code if lead else "",
        consequence_stamp=lead.consequence_stamp if lead else "",
        epilogue=lead.epilogue if lead else "",
        next_hook=lead.next_hook if lead else "",
        settled_price_usd=settled_price or None,
        deal_efficiency_pct=eff_pct,
        deal_grade=grade,
    )
