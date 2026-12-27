"""Streaming TTS sanitizer and 25/28-word clause guardrail."""

from __future__ import annotations

import re
from collections.abc import Iterable

_BOLD_MARKERS_RE = re.compile(r"\*\*|__")

TTS_SANITIZATION_RULES: list[tuple[re.Pattern[str], str]] = [
    # 0. Unwrap double-emphasis markers before stage-direction removal
    (_BOLD_MARKERS_RE, ""),
    # 1. Strip stage directions: *sighs*, [laughs], (pauses)
    (re.compile(r"\*[^*]{1,40}\*"), ""),
    (re.compile(r"\[[^\]]{1,40}\]"), ""),
    (re.compile(r"\([^)]{1,40}\)"), ""),
    # 2. Strip markdown formatting, headings, code fences, and list prefixes
    (re.compile(r"```[\s\S]*?```"), ""),
    (re.compile(r"[*_`~#>]"), ""),
    (re.compile(r"(?m)^\s*(?:[-•]|\d+\.)\s+"), ""),
    # 3. Strip URLs and emojis / non-speech pictographs
    (re.compile(r"https?://\S+"), ""),
    (re.compile(r"[\U00010000-\U0001FFFF]"), ""),
    (re.compile(r"[\u2600-\u27BF]"), ""),
    # 4. Normalize spoken symbols & currency shorthand
    (re.compile(r"\$(\d+)\s*[kK]\b"), r"\1 grand"),
    (re.compile(r"\$(\d+(?:,\d{3})*)"), r"\1 dollars"),
    (re.compile(r"\s*&\s*"), " and "),
    (re.compile(r"(\d+)\s*%"), r"\1 percent"),
    (re.compile(r"\s*/\s*"), " or "),
    # 5. Collapse excessive whitespace while preserving natural pauses (... and —)
    (re.compile(r"\.{4,}"), "..."),
    (re.compile(r"[ \t]{2,}"), " "),
]

_COMPLETE_SPAN_RE = re.compile(r"\*[^*]{1,40}\*|\[[^\]]{1,40}\]|\([^)]{1,40}\)")
_CLAUSE_BOUNDARY_RE = re.compile(r"[.?!—]")
_FLUSH_BOUNDARY_RE = re.compile(r"[\s.?!—]")
_TRAILING_URL_RE = re.compile(r"https?://\S+$")
_INCOMPLETE_SPAN_CLOSERS: dict[str, str] = {"*": "*", "[": "]", "(": ")"}
_CONTRACTION_MATCH_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"['’]s\b", re.IGNORECASE), " is"),
    (re.compile(r"['’]re\b", re.IGNORECASE), " are"),
    (re.compile(r"['’]ve\b", re.IGNORECASE), " have"),
    (re.compile(r"n['’]t\b", re.IGNORECASE), " not"),
    (re.compile(r"['’]ll\b", re.IGNORECASE), " will"),
)
MAX_WORDS = 28
_HARD_CEILING_EXTRA_WORDS = 6


def expand_contractions_for_match(text: str) -> str:
    """Normalize smart quotes and common contractions strictly for banned-phrase detection."""
    normalized = text.replace("’", "'")
    for pattern, repl in _CONTRACTION_MATCH_RULES:
        normalized = pattern.sub(repl, normalized)
    return normalized


def find_banned_phrases(text: str, banned_phrases: Iterable[str]) -> list[str]:
    """Return any banned phrases matched even across contractions (e.g. \"Talk's cheap\")."""
    if not text or not banned_phrases:
        return []
    haystack = expand_contractions_for_match(text).lower()
    hits: list[str] = []
    for phrase in banned_phrases:
        cleaned = expand_contractions_for_match(phrase).strip().lower()
        if cleaned and re.search(rf"\b{re.escape(cleaned)}\b", haystack):
            hits.append(phrase)
    return hits


def _apply_rules(raw: str) -> str:
    text = raw
    for pattern, repl in TTS_SANITIZATION_RULES:
        text = pattern.sub(repl, text)
    return text


def sanitize_tts_text(raw: str) -> str:
    """Apply the full non-streaming sanitizer pipeline."""
    return _apply_rules(raw).strip()


def _split_incomplete_span(text: str) -> tuple[str, str]:
    """Split ``text`` at the first unclosed ``*``/``[``/``(`` span."""
    for index, char in enumerate(text):
        closer = _INCOMPLETE_SPAN_CLOSERS.get(char)
        if closer is not None and closer not in text[index + 1 :]:
            return text[:index], text[index:]
    return text, ""


class StreamingSanitizer:
    """Incremental sanitizer with a hard clause-boundary word guard."""

    def __init__(
        self,
        *,
        max_words: int = MAX_WORDS,
        enforce_word_limit: bool = True,
    ) -> None:
        self.max_words = max_words
        self.enforce_word_limit = enforce_word_limit
        self.closed = False
        self._buffer = ""
        self._full = ""

    @property
    def text(self) -> str:
        return self._full

    @property
    def word_count(self) -> int:
        return len(self._full.split())

    @property
    def should_stop(self) -> bool:
        return self.closed

    def _last_flushable_cutoff(self) -> int:
        url_match = _TRAILING_URL_RE.search(self._buffer)
        searchable = (
            self._buffer[: url_match.start()] if url_match else self._buffer
        )
        cutoff = 0
        for match in _FLUSH_BOUNDARY_RE.finditer(searchable):
            cutoff = match.end()
        return cutoff

    def feed(self, chunk: str) -> str:
        if self.closed or not chunk:
            return ""

        self._buffer += chunk
        cutoff = self._last_flushable_cutoff()
        if cutoff == 0:
            return ""

        candidate = _BOLD_MARKERS_RE.sub("", self._buffer[:cutoff])
        trailing = self._buffer[cutoff:]
        candidate = _COMPLETE_SPAN_RE.sub("", candidate)
        ready, pending = _split_incomplete_span(candidate)
        self._buffer = pending + trailing

        text = _apply_rules(ready)
        if not self._full:
            text = text.lstrip()
        elif self._full.endswith(" ") and text.startswith(" "):
            text = text.lstrip(" \t")
        if not text:
            return ""

        previous = self._full
        self._full = re.sub(r"[ \t]{2,}", " ", previous + text)

        if self.enforce_word_limit:
            words = self._full.split()
            hard_cap = self.max_words + _HARD_CEILING_EXTRA_WORDS
            if len(words) > self.max_words:
                boundary = _CLAUSE_BOUNDARY_RE.search(text)
                if (
                    boundary is not None
                    and len((previous + text[: boundary.end()]).split()) <= hard_cap
                ):
                    text = text[: boundary.end()]
                    self._full = re.sub(r"[ \t]{2,}", " ", previous + text)
                    self._buffer = ""
                    self.closed = True
                elif len(words) >= hard_cap:
                    prev_count = len(previous.split())
                    allowed = max(1, hard_cap - prev_count)
                    new_words = text.split()
                    if len(new_words) > allowed:
                        lead = (
                            " "
                            if text[0].isspace()
                            and previous
                            and not previous.endswith(" ")
                            else ""
                        )
                        text = lead + " ".join(new_words[:allowed])
                    text = text.rstrip() + "."
                    self._full = re.sub(r"[ \t]{2,}", " ", previous + text)
                    self._buffer = ""
                    self.closed = True

        return text

    def flush(self) -> str:
        """Flush any held span and mark the turn complete."""
        if self.closed:
            return ""
        text = sanitize_tts_text(self._buffer)
        self._buffer = ""
        if text:
            if (
                self._full
                and not self._full.endswith(" ")
                and text[0] not in ",.;:?!"
            ):
                text = " " + text
            if self.enforce_word_limit:
                combined = re.sub(r"[ \t]{2,}", " ", self._full + text)
                if len(combined.split()) >= self.max_words + _HARD_CEILING_EXTRA_WORDS:
                    text = text.rstrip()
                    if text and text[-1] not in ".?!—":
                        text += "."
            self._full = re.sub(r"[ \t]{2,}", " ", self._full + text)
        self.closed = True
        return text

    def extend(self, chunks: Iterable[str]) -> str:
        """Convenience helper used by tests and the CLI harness."""
        return "".join(self.feed(chunk) for chunk in chunks) + self.flush()
