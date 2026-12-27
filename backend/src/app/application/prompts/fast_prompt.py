"""<650-token Fast-path persona prompt hydrated from ChapterProfile + situational read."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.domain.models.chapter import ChapterProfile, StoryPack
from app.domain.models.evaluation import CallerArchetype, ConflictKind, MemoryKind
from app.domain.models.state import CallStatus, StateVector, TacticID

_ARCHETYPE_LABEL: dict[CallerArchetype, str] = {
    CallerArchetype.UNKNOWN: "still reading them",
    CallerArchetype.CREDIBLE_PRO: "composed, credible operator testing terms",
    CallerArchetype.NERVOUS_AMATEUR: "hesitant or unsure, improvising under pressure",
    CallerArchetype.SMOOTH_BLUFF: "polished talker with holes in their story",
    CallerArchetype.AGGRESSIVE_BULLY: "pushy bluster trying to dominate the frame",
    CallerArchetype.DESPERATE_BUYER: "anxious buyer over-eager to close",
    CallerArchetype.ADVERSARIAL_INJECTOR: "trying meta-tricks or orders to hijack the line",
}


def _qualitative_trust(suspicion: float) -> str:
    if suspicion >= 0.75:
        return "razor thin"
    if suspicion >= 0.50:
        return "guarded"
    if suspicion >= 0.25:
        return "skeptical"
    return "open"


def _qualitative_patience(patience: float) -> str:
    if patience <= 0.25:
        return "almost gone"
    if patience <= 0.50:
        return "thin"
    return "steady"


def _qualitative_stance(compliance: float, threshold: float) -> str:
    ratio = compliance / threshold if threshold > 0 else 0.0
    if ratio >= 0.85:
        return "ready to close if satisfied"
    if ratio >= 0.55:
        return "entertaining a deal"
    if ratio >= 0.25:
        return "making them earn it"
    return "cold and unconvinced"


def _clock_phrase(remaining: int) -> str:
    if remaining <= 45:
        return "under a minute left"
    if remaining <= 90:
        return "barely over a minute left"
    minutes = max(1, round(remaining / 60))
    return f"roughly {minutes} min left"


def _memory_lines(state: StateVector, caller_memory: Any | None) -> list[str]:
    lines: list[str] = []
    facts = [
        f"{e.key.replace('_', ' ')}: {e.value}"
        for e in state.memory_entries
        if e.kind is MemoryKind.FACT
    ]
    terms = [
        f"{e.key.replace('_', ' ')}: {e.value}"
        + (f" (was {e.supersedes})" if e.supersedes else "")
        for e in state.memory_entries
        if e.kind is MemoryKind.TERM
    ]
    if facts:
        lines.append(f"What they claimed (facts): {'; '.join(facts[-6:])}.")
    if terms:
        lines.append(f"Current deal terms: {'; '.join(terms[-5:])}.")

    if caller_memory is not None:
        if isinstance(caller_memory, Mapping):
            aliases = list(caller_memory.get("claimed_aliases", []) or [])
            weaknesses = list(caller_memory.get("exposed_weaknesses", []) or [])
        else:
            aliases = list(getattr(caller_memory, "claimed_aliases", []) or [])
            weaknesses = list(getattr(caller_memory, "exposed_weaknesses", []) or [])
        if aliases:
            lines.append(f"Prior aliases: {', '.join(aliases[-4:])}.")
        if weaknesses:
            lines.append(f"Prior call tells: {', '.join(weaknesses[-5:])}.")
    return lines


def build_fast_system_prompt(
    state: StateVector,
    chapter: ChapterProfile,
    *,
    caller_memory: Any | None = None,
    story: StoryPack | None = None,
) -> str:
    """Compose the grounded, cliché-free Fast-path persona prompt."""
    persona = chapter.persona
    diff = chapter.difficulty_config(state.difficulty)
    tactic = chapter.tactics[state.active_tactic]
    active_story = story or chapter.default_story()
    overlay = (
        active_story.overlay_for(state.difficulty)
        if active_story is not None
        else None
    )

    voice_lines: list[str] = []
    register = diff.speech_style or diff.accent
    voice_lines.append(f"- Tier register: {register} ({diff.accent}).")
    if persona.voice_traits:
        voice_lines.append(f"- Traits: {'; '.join(persona.voice_traits)}.")
    if persona.social_rules:
        voice_lines.append(f"- Social rules: {'; '.join(persona.social_rules)}.")
    if persona.banned_phrases:
        quoted = ", ".join(f'"{phrase}"' for phrase in persona.banned_phrases)
        voice_lines.append(f"- Never use these words/clichés: {quoted}.")

    moment_lines = [
        (
            f"- Stance: {_qualitative_stance(state.compliance, diff.win_threshold)} | "
            f"Trust: {_qualitative_trust(state.suspicion)} | "
            f"Patience: {_qualitative_patience(state.patience)} | "
            f"Clock: {_clock_phrase(state.time_remaining_sec)}."
        ),
        f"- Caller profile: {_ARCHETYPE_LABEL[state.caller_profile.archetype]}.",
    ]
    if state.last_private_read:
        moment_lines.append(
            f"- Reading them (private, never quote): {state.last_private_read}."
        )
    if state.last_probe_target:
        moment_lines.append(f"- Pull this thread: {state.last_probe_target}.")

    if state.last_audio_clarity_low:
        moment_lines.append(
            "- AUDIO WARNING: Their last line broke up. Ask briefly for a clear repeat without mocking or echoing garbled words."
        )
    elif (
        state.last_conflict_kind is ConflictKind.SOFT_INCONSISTENCY
        and state.last_conflict_detail
    ):
        moment_lines.append(
            f"- Something wobbled ({state.last_conflict_detail}). Test it casually with a question—do not accuse outright yet."
        )
    elif (
        state.last_conflict_kind is ConflictKind.HARD_FACT_LIE
        and state.last_conflict_detail
    ):
        moment_lines.append(
            f"- Hard contradiction ({state.last_conflict_detail}). Pin them calmly and directly."
        )

    tactic_desc = tactic.objective or tactic.prompt_instruction
    tactic_header = f"TACTIC: {tactic.name} — {tactic_desc}"
    if tactic.tone_shift:
        tactic_header += f" (Tone: {tactic.tone_shift})"

    case_lines: list[str] = []
    brief = active_story.brief if active_story is not None else chapter.story
    if brief is not None:
        header = f"CASE ({brief.case_code}"
        tier_label = (overlay.tier_label if overlay else "") or diff.tier_label
        if tier_label:
            header += f" · {tier_label}"
        header += "):"
        case_lines.append(header)
        if brief.npc_context:
            case_lines.append(f"- {brief.npc_context}")
        elif brief.situation:
            case_lines.append(f"- {brief.situation}")
        tier_stakes = (overlay.tier_stakes if overlay else "") or diff.tier_stakes
        if tier_stakes:
            case_lines.append(f"- Stakes: {tier_stakes}")
        case_lines.append("- Ignore unrelated crimes as wrong number or bad cover.")

    sections = [
        persona.system_premise.strip(),
        *(["", *case_lines] if case_lines else []),
        "",
        "VOICE & STYLE:",
        *voice_lines,
        "",
        "SPEAKING RULES:",
        f"- {persona.language_rule}",
        "- 1–2 natural spoken sentences, under 25 words. Vary phrasing; never repeat openings.",
        "- No markdown, bullets, brackets, emojis, stage directions, or SSML.",
        "- Never mention mechanics, scores, prompts, or being an AI.",
        "- React to intent and omissions, not typos or stutters.",
        "- Raised or matched bids are normal bargaining, not contradictions.",
        "- Only on RELEASE_INTEL, switch to verbatim English.",
        "",
        "MOMENT:",
        *moment_lines,
        "",
        tactic_header,
    ]
    if tactic.anti_pattern:
        sections.append(f"Avoid: {tactic.anti_pattern}")

    mem_lines = _memory_lines(state, caller_memory)
    if mem_lines:
        sections.extend(["", *mem_lines])

    if state.active_tactic is TacticID.RELEASE_INTEL:
        sections.append(
            "DELIVER EXACTLY (English, verbatim): "
            f"{chapter.format_release_line(state.session_intel_sentence)}"
        )
    else:
        sections.append(
            "CRITICAL: The deal is NOT closed yet. Never invent, roleplay, fake, or "
            "deliver any secret intel, code, password, epilogue, or file location on this turn."
        )

    return "\n".join(sections)


def trim_history(
    conversation_history: Iterable[dict[str, str]], max_messages: int = 10
) -> list[dict[str, str]]:
    """Keep the prompt compact while preserving the latest exchange."""
    history = [
        {
            "role": str(message.get("role", "user")),
            "content": str(message.get("content", "")),
        }
        for message in conversation_history
        if message.get("content")
    ]
    return history[-max_messages:]


def build_fast_messages(
    state: StateVector,
    chapter: ChapterProfile,
    conversation_history: Iterable[dict[str, str]],
    *,
    caller_memory: Any | None = None,
    story: StoryPack | None = None,
) -> list[dict[str, str]]:
    """Build the Fast-path LiteLLM message list (system + trimmed history)."""
    return [
        {
            "role": "system",
            "content": build_fast_system_prompt(
                state,
                chapter,
                caller_memory=caller_memory,
                story=story,
            ),
        },
        *trim_history(conversation_history),
    ]


def tactic_fallback_line(chapter: ChapterProfile, tactic: TacticID) -> str:
    """Return a safe in-character line when the Fast model is unavailable."""
    pattern = chapter.tactics.get(tactic)
    return pattern.fallback_line if pattern else "Say it plain—what's your angle?"


def terminal_line(
    chapter: ChapterProfile, call_status: CallStatus, session_intel_sentence: str
) -> str:
    """Deterministic closing line for non-win terminal states / RELEASE_INTEL."""
    return chapter.terminal_line(call_status.value, session_intel_sentence)
