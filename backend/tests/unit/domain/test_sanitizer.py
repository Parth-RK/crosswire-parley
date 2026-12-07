"""T1-SAN-01/02 — streaming TTS sanitizer and 28-word clause cap."""

from __future__ import annotations

from app.domain.services.sanitizer import StreamingSanitizer, sanitize_tts_text


def test_sanitizer_strips_artifacts_and_normalizes_speech() -> None:
    raw = (
        "*sighs* Fine, **deal** at 50% — $50k cash. [laughs] (pauses) "
        "Visit https://example.com now & bring the file. \U0001f600"
    )
    cleaned = sanitize_tts_text(raw)
    assert "deal" in cleaned
    assert "*" not in cleaned
    assert "[" not in cleaned and "]" not in cleaned
    assert "(" not in cleaned and ")" not in cleaned
    assert "https" not in cleaned
    assert "**" not in cleaned
    assert "50 percent" in cleaned
    assert "50 grand" in cleaned
    assert " and " in cleaned
    assert "\U0001f600" not in cleaned


def test_streaming_preserves_bold_space_tokens_and_split_patterns() -> None:
    sanitizer = StreamingSanitizer()
    chunks = [
        "Fine.",
        " ",
        "**de",
        "al**",
        " ",
        "at",
        " ",
        "$",
        "50",
        "k",
        " ",
        "visit",
        " ",
        "https://example.",
        "com",
        " ",
        "now.",
    ]
    emitted = sanitizer.extend(chunks)
    assert "Fine. deal" in emitted
    assert "50 grand" in emitted
    assert "https" not in emitted
    assert "example" not in emitted
    assert "*" not in emitted


def test_streaming_hard_ceiling_caps_punctuation_free_runon() -> None:
    sanitizer = StreamingSanitizer(max_words=10)
    chunks = [f"word{i} " for i in range(25)]
    collected = "".join(sanitizer.feed(chunk) for chunk in chunks)
    assert sanitizer.closed is True
    assert collected.endswith(".")
    assert sanitizer.word_count == 16


def test_streaming_strips_stage_direction_split_across_chunks() -> None:
    sanitizer = StreamingSanitizer()
    emitted = sanitizer.extend(["You think ", "*sigh", "s*", " I'm bluffing?"])
    assert "sigh" not in emitted.lower()
    assert emitted == "You think I'm bluffing?"


def test_streaming_word_guard_closes_at_clause_boundary() -> None:
    sanitizer = StreamingSanitizer()
    chunk = " ".join(["word"] * 30) + ". trailing words that must not pass."
    emitted = sanitizer.feed(chunk)

    assert sanitizer.closed is True
    assert emitted.rstrip().endswith(".")
    assert "trailing" not in emitted
    assert sanitizer.word_count > 28


def test_release_intel_sentence_ignores_word_guard() -> None:
    sanitizer = StreamingSanitizer(enforce_word_limit=False)
    chunk = " ".join(["word"] * 40) + "."
    emitted = sanitizer.feed(chunk)
    assert sanitizer.closed is False
    assert emitted.rstrip().endswith(".")
    assert sanitizer.flush() == ""
    assert sanitizer.closed is True
