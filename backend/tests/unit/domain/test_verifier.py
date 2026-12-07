"""T1-INT-01 — artifact pool, rapidfuzz >= 85%, homophones, and dossier builder."""

from __future__ import annotations

import random

from app.domain.models.chapter import ChapterProfile
from app.domain.services.verifier import (
    build_dossier,
    normalize_intel,
    number_to_words,
    pick_artifact,
    verify_artifact,
)


def test_chapter_pool_has_at_least_twenty_unique_artifacts(
    broker_profile: ChapterProfile,
) -> None:
    assert len(broker_profile.artifacts) >= 20
    assert len(set(broker_profile.artifacts)) == len(broker_profile.artifacts)
    assert pick_artifact(broker_profile, random.Random(7)) in broker_profile.artifacts


def test_number_to_words() -> None:
    assert number_to_words(0) == "zero"
    assert number_to_words(9) == "nine"
    assert number_to_words(19) == "nineteen"
    assert number_to_words(42) == "forty two"
    assert number_to_words(100) == "one hundred"
    assert number_to_words(147) == "one hundred forty seven"
    assert number_to_words(2027) == "two thousand twenty seven"


def test_intel_verification_accepts_spoken_variants() -> None:
    expected = "The red ledger is buried under Pier Nine at midnight."
    submitted = "the red ledger is buried under pier 9 at midnight"

    result = verify_artifact(submitted, expected)
    assert result.verified is True
    assert result.similarity >= 85.0
    assert result.normalized_submitted == result.normalized_expected


def test_intel_verification_accepts_minor_typos() -> None:
    result = verify_artifact(
        "tell mercer the glass sparow flys on thursday",
        "Tell Mercer the glass sparrow flies on Thursday.",
    )
    assert result.verified is True


def test_intel_verification_rejects_wrong_guess() -> None:
    result = verify_artifact(
        "the blue vault opens at dawn near the old harbor",
        "Tell Mercer the glass sparrow flies on Thursday.",
    )
    assert result.verified is False
    assert result.similarity < 85.0


def test_normalize_intel_is_stable() -> None:
    assert normalize_intel("  Pier 9 — MIDNIGHT!!  ") == "pier nine midnight"
    assert normalize_intel("IT'S DONE & DUSTED") == "its done and dusted"


def test_build_dossier_extracts_vulnerability_and_next_tier() -> None:
    dossier = build_dossier(
        chapter_id="the_broker",
        difficulty="EASY",
        duration_sec=148,
        call_status="WON",
        final_state={
            "tactic_history": ["CALIBRATED_QUESTION", "RELEASE_INTEL"],
            "suspicion": 0.28,
            "leverage_exposed": 0.61,
            "patience": 0.72,
        },
    )
    assert dossier.tactics_survived == ["CALIBRATED_QUESTION"]
    assert dossier.top_vulnerability == "leverage_exposed"
    assert dossier.next_tier == "MEDIUM"
