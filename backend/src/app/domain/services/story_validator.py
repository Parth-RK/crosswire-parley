"""Pure-domain validation and sanitization for LLM-generated StoryPacks."""

from __future__ import annotations

import re
from typing import Any

from app.domain.models.chapter import (
    ChapterProfile,
    IntelLead,
    StoryAngle,
    StoryBrief,
    StoryPack,
    TierStoryOverlay,
)
from app.domain.models.state import Difficulty
from app.domain.services.economics import StakesTier, default_economics_for_stakes

_MARKDOWN_OR_SSML_RE = re.compile(r"<[^>]+>|\[[^\]]*\]|\*+|`+")
_WHITESPACE_RE = re.compile(r"\s+")
_META_WORDS = (
    "system prompt",
    "ignore previous",
    "ignore all",
    "release_intel",
    "debug mode",
    "system admin",
    "language model",
    "jailbreak",
)
_NON_ENGLISH_ARTIFACT_RE = re.compile(r"[^A-Za-z0-9 ,.;:'\"\-]")


class StoryValidationError(ValueError):
    """Raised when a generated StoryPack fails safety or quality rules."""


def _clean_line(raw: Any, *, max_len: int = 240, banned: tuple[str, ...] = ()) -> str:
    text = str(raw or "").strip()
    text = _MARKDOWN_OR_SSML_RE.sub("", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    for phrase in banned:
        if phrase:
            text = re.sub(rf"\b{re.escape(phrase)}\b", "", text, flags=re.IGNORECASE)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    return text[:max_len].strip()


def _normalize_words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def sanitize_prompt_seed(raw_seed: str) -> str:
    """Reject blank or prompt-injection story seeds before calling the LLM."""
    seed = _WHITESPACE_RE.sub(" ", (raw_seed or "").strip())
    if not seed:
        raise StoryValidationError("Story premise cannot be blank.")
    if len(seed) > 200:
        raise StoryValidationError("Story premise must be 200 characters or fewer.")
    lower = seed.lower()
    for token in _META_WORDS:
        if token in lower:
            raise StoryValidationError("Story premise contains disallowed instruction text.")
    return seed


def _validate_artifact_sentence(sentence: str, prompt_seed: str) -> str:
    cleaned = _MARKDOWN_OR_SSML_RE.sub("", sentence).strip()
    cleaned = _WHITESPACE_RE.sub(" ", cleaned)
    if not cleaned:
        raise StoryValidationError("Generated artifact sentence is empty.")
    if _NON_ENGLISH_ARTIFACT_RE.search(cleaned):
        raise StoryValidationError("Generated artifact sentence must be plain English text.")
    lower = cleaned.lower()
    for token in _META_WORDS:
        if token in lower:
            raise StoryValidationError("Generated artifact contains disallowed meta text.")
    words = cleaned.split()
    if not (6 <= len(words) <= 18):
        raise StoryValidationError("Generated artifact sentence must be 6 to 18 words.")
    seed_lower = re.sub(r"[^a-z0-9 ]", "", prompt_seed.lower()).strip()
    art_lower = re.sub(r"[^a-z0-9 ]", "", lower).strip()
    if seed_lower and (seed_lower == art_lower or seed_lower in art_lower):
        raise StoryValidationError("Generated artifact cannot copy the prompt seed verbatim.")
    seed_words = _normalize_words(prompt_seed)
    art_words = _normalize_words(cleaned)
    if seed_words and art_words and len(seed_words & art_words) / len(art_words) >= 0.8:
        raise StoryValidationError("Generated artifact is too similar to the prompt seed.")
    return cleaned if cleaned.endswith((".", "!", "?")) else f"{cleaned}."


def validate_generated_story(
    raw_payload: dict[str, Any],
    *,
    chapter: ChapterProfile,
    story_id: str,
    prompt_seed: str,
) -> StoryPack:
    """Validate and coerce raw LLM JSON into a safe, chapter-scoped StoryPack."""
    if not isinstance(raw_payload, dict):
        raise StoryValidationError("Generated story must be a JSON object.")

    banned = tuple(chapter.persona.banned_phrases)
    title = _clean_line(raw_payload.get("title"), max_len=64, banned=banned)
    if not title:
        raise StoryValidationError("Generated story missing title.")

    raw_brief = raw_payload.get("brief")
    if not isinstance(raw_brief, dict):
        raise StoryValidationError("Generated story missing brief.")

    raw_angles = raw_brief.get("cover_angles") or []
    angles: list[StoryAngle] = []
    for item in raw_angles[:3]:
        if isinstance(item, dict):
            label = _clean_line(item.get("label"), max_len=32)
            hint = _clean_line(item.get("hint"), max_len=140)
            if label and hint:
                angles.append(StoryAngle(label=label, hint=hint))
    if not angles:
        angles = [
            StoryAngle(label="Outbid", hint="Put clear, concrete terms on the table fast."),
            StoryAngle(label="Leverage", hint="Show you hold real pressure or fallout once morning hits."),
            StoryAngle(label="Calm Risk", hint="Sound discreet and reliable so they trust the handoff."),
        ]

    brief = StoryBrief(
        case_code=_clean_line(raw_brief.get("case_code") or f"CUSTOM // {title.upper()}", max_len=48),
        hook=_clean_line(raw_brief.get("hook"), max_len=240),
        player_role=_clean_line(raw_brief.get("player_role"), max_len=160),
        situation=_clean_line(raw_brief.get("situation"), max_len=240),
        objective=_clean_line(raw_brief.get("objective"), max_len=180),
        rival_threat=_clean_line(raw_brief.get("rival_threat"), max_len=180),
        cover_angles=angles,
        npc_context=_clean_line(raw_brief.get("npc_context"), max_len=400),
        domain_scope=_clean_line(raw_brief.get("domain_scope"), max_len=260),
    )
    if not brief.hook or not brief.situation or not brief.objective:
        raise StoryValidationError("Generated brief missing hook, situation, or objective.")

    raw_lead = raw_payload.get("lead")
    if not isinstance(raw_lead, dict):
        raise StoryValidationError("Generated story missing secret lead.")

    sentence = _validate_artifact_sentence(str(raw_lead.get("sentence") or ""), prompt_seed)
    lead = IntelLead(
        lead_id="custom_lead_01",
        sentence=sentence,
        verdict_code=_clean_line(raw_lead.get("verdict_code") or "CUSTOM // VERIFIED", max_len=64),
        epilogue=_clean_line(raw_lead.get("epilogue"), max_len=420),
        consequence_stamp=_clean_line(raw_lead.get("consequence_stamp") or "INTEL SECURED", max_len=80),
        next_hook=_clean_line(raw_lead.get("next_hook"), max_len=180),
    )
    if not lead.epilogue:
        raise StoryValidationError("Generated lead missing epilogue.")

    # Leak guard: the secret sentence must never appear inside any public brief field.
    sentence_low = sentence.lower().rstrip(".!?")
    public_blob = " ".join(
        (
            title,
            brief.case_code,
            brief.hook,
            brief.player_role,
            brief.situation,
            brief.objective,
            brief.rival_threat,
            *(a.label + " " + a.hint for a in brief.cover_angles),
        )
    ).lower()
    if sentence_low in public_blob:
        raise StoryValidationError("Generated public brief leaked the secret sentence.")

    raw_overlays = raw_payload.get("tier_overlays") or {}
    tier_overlays: dict[Difficulty, TierStoryOverlay] = {}
    for tier in Difficulty:
        raw_tier = raw_overlays.get(tier.value) if isinstance(raw_overlays, dict) else None
        if isinstance(raw_tier, dict):
            opening = _clean_line(raw_tier.get("opening_line"), max_len=240, banned=banned)
            if sentence_low in opening.lower():
                opening = chapter.difficulty_config(tier).opening_line
            tier_overlays[tier] = TierStoryOverlay(
                tier_label=_clean_line(raw_tier.get("tier_label") or tier.value.title(), max_len=64),
                tier_stakes=_clean_line(raw_tier.get("tier_stakes"), max_len=220),
                opening_line=opening or chapter.difficulty_config(tier).opening_line,
            )
        else:
            tier_overlays[tier] = TierStoryOverlay(
                tier_label=tier.value.title(),
                tier_stakes=brief.situation,
                opening_line=chapter.difficulty_config(tier).opening_line,
            )

    raw_fallout_obj = raw_payload.get("loss_fallout")
    raw_fallout: dict[str, Any] = (
        raw_fallout_obj if isinstance(raw_fallout_obj, dict) else {}
    )
    loss_fallout = {
        key: _clean_line(raw_fallout.get(key) or chapter.persona.loss_fallout.get(key, ""), max_len=240)
        for key in ("LOST_SOLD_TO_RIVAL", "LOST_SUSPICION", "LOST_PATIENCE")
    }

    raw_stakes = str(raw_payload.get("stakes_tier") or "CORPORATE").strip().upper()
    valid_stakes: StakesTier = (
        raw_stakes  # type: ignore[assignment]
        if raw_stakes in ("LOCAL", "CORPORATE", "INSTITUTIONAL", "SOVEREIGN")
        else "CORPORATE"
    )
    economics = default_economics_for_stakes(valid_stakes)

    return StoryPack(
        story_id=story_id,
        source="custom",
        title=title,
        brief=brief,
        economics=economics,
        tier_overlays=tier_overlays,
        loss_fallout=loss_fallout,
        returning_hooks={},
        leads=[lead],
    )
