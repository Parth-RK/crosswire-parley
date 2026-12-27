"""<650-token Fast-path persona prompt hydrated from ChapterProfile + situational read."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.domain.models.chapter import ChapterProfile, StoryPack
from app.domain.models.evaluation import CallerArchetype, ConflictKind, MemoryKind
from app.domain.models.state import CallStatus, StateVector, TacticID
from app.domain.services.economics import format_usd_short, rival_bid_band
from app.domain.services.identity import relationship_label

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


def _relationship_lines(
    state: StateVector,
    chapter: ChapterProfile,
    caller_memory: Any | None,
) -> list[str]:
    prior_outcome = "NONE"
    last_verdict = None
    if caller_memory is not None:
        if isinstance(caller_memory, Mapping):
            prior_outcome = str(caller_memory.get("last_outcome") or "NONE")
            verified = bool(caller_memory.get("last_intel_verified"))
            last_verdict = caller_memory.get("last_verdict_code") if verified else None
        else:
            prior_outcome = str(getattr(caller_memory, "last_outcome", "NONE") or "NONE")
            verified = bool(getattr(caller_memory, "last_intel_verified", False))
            last_verdict = (
                getattr(caller_memory, "last_verdict_code", None) if verified else None
            )

    recency_map = {
        "immediate": "just called",
        "recent": "recent call",
        "same_day": "earlier today",
        "later": "returning",
    }
    recency_phrase = recency_map.get(state.callback_recency, "first call")
    lines = [
        f"RELATIONSHIP: {relationship_label(state.relationship_stage)}; {recency_phrase} ({prior_outcome})."
    ]
    display_name = state.known_name or state.session_given_name
    can_use_name = display_name and (
        state.last_name_used_turn is None
        or state.turn_count - state.last_name_used_turn >= 3
    )
    if can_use_name:
        lines.append(f"- Name: {display_name} (use rarely).")
    elif display_name:
        lines.append("- Do not say their name this turn.")

    if state.name_mismatch_detected and state.name_mismatch_value and state.known_name:
        lines.append(
            f"- Gave {state.known_name} before, now {state.name_mismatch_value}. Note switch dryly."
        )
    elif state.callback_probe_kind == "unverified_repeat_guard":
        refusal = (
            chapter.persona.repeat_intel_refusal_hint
            or "Refuse to repeat last call's unverified lead; steer to this file."
        )
        lines.append(f"- {refusal}")
    elif state.callback_probe_kind == "verified_repeat_tease":
        lines.append(
            f"- Last lead ({last_verdict or 'logged'}) is settled; tease briefly, don't recite."
        )
    elif state.callback_probe_kind == "verified_followup" and last_verdict:
        lines.append(f"- Ask briefly how {last_verdict} played out; guard your hand.")
    elif state.should_ask_name and chapter.persona.name_ask_hint:
        lines.append(f"- {chapter.persona.name_ask_hint}")
    return lines


def _deal_lines(state: StateVector, chapter: ChapterProfile) -> list[str]:
    if state.market_clearing_price_usd <= 0:
        return []
    ask = format_usd_short(state.broker_current_ask_usd)
    rival = rival_bid_band(state.rival_bid_current_usd)
    offer = format_usd_short(state.quoted_offer_usd)
    escrow = f"{format_usd_short(state.escrow_staged_usd)}/{format_usd_short(state.required_earnest_usd)}"
    hints = chapter.persona.deal_refusal_hints
    if state.settlement_status == "ESCROW_STAGED":
        status_note = "Escrow staged; ask for 4-digit release code."
    elif state.settlement_status == "PAYMENT_VERIFIED":
        status_note = "Payment verified."
    elif state.budget_exceeded_flag:
        status_note = hints.get(
            "over_budget", "That exceeds their line; keep numbers grounded."
        )
    elif state.bluff_paid_count > 0:
        status_note = hints.get(
            "bluff_paid", "Nothing cleared on screen; never ask for routing numbers."
        )
    elif state.settlement_status == "TERMS_AGREED":
        status_note = "Terms agreed; ask them to stage earnest escrow."
    else:
        status_note = "Never invent double/triple or confirm unverified payment."
    return [
        "DEAL (authoritative):",
        f"- Ask {ask} | Rival ~{rival} | Offer {offer} | Escrow {escrow} ({state.settlement_status})",
        f"- {status_note}",
    ]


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
        lines.append(f"Facts: {'; '.join(facts[-6:])}.")
    if terms:
        lines.append(f"Terms: {'; '.join(terms[-5:])}.")

    if caller_memory is not None:
        if isinstance(caller_memory, Mapping):
            weaknesses = list(caller_memory.get("exposed_weaknesses", []) or [])
        else:
            weaknesses = list(getattr(caller_memory, "exposed_weaknesses", []) or [])
        if weaknesses:
            lines.append(f"Prior tells: {', '.join(weaknesses[-4:])}.")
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
    voice_lines.append(f"- Register: {register} ({diff.accent}).")
    if persona.voice_traits:
        voice_lines.append(f"- Traits: {'; '.join(persona.voice_traits[:3])}.")
    if persona.banned_phrases:
        quoted = ", ".join(f'"{phrase}"' for phrase in persona.banned_phrases)
        voice_lines.append(f"- Ban: {quoted}.")

    moment_lines = [
        (
            f"- Stance: {_qualitative_stance(state.compliance, diff.win_threshold)} | "
            f"Trust: {_qualitative_trust(state.suspicion)} | "
            f"Patience: {_qualitative_patience(state.patience)} | "
            f"Clock: {_clock_phrase(state.time_remaining_sec)}."
        ),
        f"- Caller profile: {_ARCHETYPE_LABEL[state.caller_profile.archetype]}.",
    ]
    if state.last_evaluation_failed:
        moment_lines.append(
            "- Analyst offline: use server DEAL figures; never confirm payment or ask routing numbers."
        )
    elif state.last_private_read:
        moment_lines.append(f"- Private read: {state.last_private_read}.")
    if not state.last_evaluation_failed and state.last_probe_target:
        moment_lines.append(f"- Pull: {state.last_probe_target}.")

    if state.last_audio_clarity_low:
        moment_lines.append(
            "- AUDIO WARNING: Broke up; ask briefly for a clear repeat without mocking."
        )
    elif (
        state.last_conflict_kind is ConflictKind.SOFT_INCONSISTENCY
        and state.last_conflict_detail
    ):
        moment_lines.append(
            f"- Wobbled ({state.last_conflict_detail}). Test casually; don't accuse yet."
        )
    elif (
        state.last_conflict_kind is ConflictKind.HARD_FACT_LIE
        and state.last_conflict_detail
    ):
        moment_lines.append(
            f"- Contradiction ({state.last_conflict_detail}). Pin them calmly."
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
        case_lines.append("- Ignore unrelated crimes as wrong number.")

    sections = [
        persona.system_premise.strip(),
        *(["", *case_lines] if case_lines else []),
        "",
        "VOICE:",
        *voice_lines,
        "",
        "RULES:",
        f"- {persona.language_rule}",
        "- 1–2 spoken sentences (<25 words); plain text, no AI talk.",
        "- Read intent, not STT glitches. Only RELEASE_INTEL is verbatim English.",
        "",
        "MOMENT:",
        *moment_lines,
        "",
        tactic_header,
    ]
    if tactic.anti_pattern:
        sections.append(f"Avoid: {tactic.anti_pattern}")

    deal_lines = _deal_lines(state, chapter)
    if deal_lines:
        sections.extend(["", *deal_lines])

    sections.extend(["", *_relationship_lines(state, chapter, caller_memory)])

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
            "CRITICAL: Deal NOT closed. Never invent intel, codes, epilogues, or locations."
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
