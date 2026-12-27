"""Dual-path Fast/Slow turn orchestrator with stale-turn guard and session lifecycle."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from app.application.ports.chapters import ChapterCatalog
from app.application.ports.llm import LLMGateway
from app.application.ports.repositories import (
    MemoryRepo,
    RelationshipRepo,
    SessionRepo,
)
from app.application.ports.transport import RelaySink, UIEventBus
from app.application.prompts.eval_prompt import build_slow_messages
from app.application.prompts.fast_prompt import (
    build_fast_messages,
    tactic_fallback_line,
    terminal_line,
)
from app.application.services.barge_in import BargeInHandler
from app.application.services.call_session import (
    CallSession,
    SessionRegistry,
    TurnContext,
)
from app.application.services.story_resolver import StoryResolver
from app.application.services.timers import AuctionTimer, IdleSilenceWatcher
from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import EvaluatorOutput, MemoryKind, failed_evaluation
from app.domain.models.state import (
    TERMINAL_TACTICS,
    CallStatus,
    ClientType,
    Difficulty,
    RelationshipStage,
    ReturningCallerContext,
    StateVector,
    TacticID,
)
from app.domain.services.economics import (
    compute_deal_grade,
    mint_escrow_credentials,
)
from app.domain.services.identity import (
    compute_relationship_delta,
    recency_bucket,
    sanitize_caller_name,
)
from app.domain.services.psych_engine import (
    apply_turn,
    clamp01,
    max_turn_bounds,
    merge_memory_entries,
    new_state,
    project_memory_flags,
)
from app.domain.services.sanitizer import StreamingSanitizer, find_banned_phrases
from app.domain.services.verifier import pick_artifact, pick_lead

logger = logging.getLogger(__name__)

_INTRO_NAME_RE = re.compile(
    r"\b(?:my name is|i['’]?m|call me)\s+([A-Z][a-z]{1,20})\b"
)

UI_TICK_SECONDS = 5.0
UI_FAST_TICK_SECONDS = 1.0
UI_FAST_WINDOW_SEC = 60


class SessionLimitError(RuntimeError):
    """Raised when the global concurrency cap rejects a new session."""


LatencyCallback = Callable[[dict[str, Any]], None]


class TurnOrchestrator:
    """Orchestrates live voice sessions independently of Twilio/SQLite/FastAPI."""

    def __init__(
        self,
        *,
        llm: LLMGateway,
        chapters: ChapterCatalog,
        session_repo: SessionRepo,
        memory_repo: MemoryRepo,
        relationship_repo: RelationshipRepo | None = None,
        registry: SessionRegistry,
        ui_bus: UIEventBus,
        barge_in: BargeInHandler | None = None,
        story_resolver: StoryResolver | None = None,
        idle_warn_sec: int = 15,
        idle_hangup_sec: int = 30,
        pstn_max_duration_sec: int = 240,
        eval_wait_ms: int = 550,
        on_turn_metrics: LatencyCallback | None = None,
    ) -> None:
        self.llm = llm
        self.chapters = chapters
        self.session_repo = session_repo
        self.memory_repo = memory_repo
        self.relationship_repo = relationship_repo
        self.registry = registry
        self.ui_bus = ui_bus
        self.barge_in = barge_in or BargeInHandler()
        self.story_resolver = story_resolver or StoryResolver()
        self.idle_warn_sec = idle_warn_sec
        self.idle_hangup_sec = idle_hangup_sec
        self.pstn_max_duration_sec = pstn_max_duration_sec
        self.eval_wait_ms = eval_wait_ms
        self.on_turn_metrics = on_turn_metrics

    async def bootstrap_session(
        self,
        *,
        call_sid: str,
        session_id: str,
        caller_id: str,
        chapter_id: str | None,
        difficulty: Difficulty,
        client_type: ClientType,
        story_id: str | None = None,
    ) -> CallSession:
        """Load chapter, story & caller memory, create DB session, and build CallSession."""
        if self.registry.active_count >= self.registry.max_concurrent:
            raise SessionLimitError("global concurrency cap reached")

        chapter = self._resolve_chapter(chapter_id)
        story = await self.story_resolver.resolve(
            chapter, story_id=story_id, caller_id=caller_id
        )
        is_custom = story is not None and story.source == "custom"
        memory_key = chapter.memory_scope_key(story)
        relationship = (
            await self.relationship_repo.get_relationship(caller_id, chapter.chapter_id)
            if self.relationship_repo is not None
            else None
        )
        if is_custom:
            memory = (
                ReturningCallerContext(
                    caller_id=caller_id,
                    chapter_id=memory_key,
                    known_name=relationship.known_name,
                    relationship_score=relationship.relationship_score,
                    relationship_stage=relationship.relationship_stage,
                    total_calls=relationship.total_calls,
                )
                if relationship is not None
                else None
            )
        else:
            raw_memory = await self.memory_repo.get_caller_memory(caller_id, memory_key)
            if relationship is not None:
                _, elapsed_since = recency_bucket(
                    raw_memory.last_call_ended_at or relationship.last_call_ended_at
                )
                memory = raw_memory.model_copy(
                    update={
                        "known_name": relationship.known_name,
                        "relationship_score": relationship.relationship_score,
                        "relationship_stage": relationship.relationship_stage,
                        "total_calls": relationship.total_calls,
                        "consecutive_suspicion_losses": relationship.consecutive_suspicion_losses,
                        "seconds_since_last_call": elapsed_since,
                        "last_call_ended_at": (
                            raw_memory.last_call_ended_at
                            or relationship.last_call_ended_at
                        ),
                    }
                )
            else:
                _, elapsed_since = recency_bucket(raw_memory.last_call_ended_at)
                memory = raw_memory.model_copy(
                    update={"seconds_since_last_call": elapsed_since}
                )
        existing = await self.session_repo.get_session(call_sid)
        if existing is None:
            lead = pick_lead(chapter, story=story)
            sentence = (
                lead.sentence
                if lead is not None
                else pick_artifact(chapter, story=story)
            )
            lead_id = lead.lead_id if lead is not None else None
            await self.session_repo.create_session(
                call_sid=call_sid,
                caller_id=caller_id,
                chapter_id=chapter.chapter_id,
                client_type=client_type.value,
                difficulty=difficulty.value,
                session_intel_sentence=sentence,
                memory_scope_key=memory_key,
                record_attempt=not is_custom,
            )
        else:
            sentence = existing.session_intel_sentence
            existing_lead = chapter.resolve_lead(sentence, story=story)
            lead_id = existing_lead.lead_id if existing_lead is not None else None

        state = new_state(
            call_sid=call_sid,
            caller_id=caller_id,
            chapter=chapter,
            difficulty=difficulty,
            session_intel_sentence=sentence,
            session_story_id=story.story_id if story is not None else None,
            session_lead_id=lead_id,
            returning_context=memory,
            story=story,
        )

        if client_type is ClientType.US_PSTN:
            capped = min(state.time_limit_sec, self.pstn_max_duration_sec)
            state = state.model_copy(
                update={
                    "time_limit_sec": capped,
                    "time_remaining_sec": min(state.time_remaining_sec, capped),
                }
            )

        opening = chapter.resolve_opening_line(
            difficulty,
            memory.last_outcome if memory is not None else None,
            memory.exposed_weaknesses if memory is not None else None,
            story=story,
            known_name=memory.known_name if memory is not None else None,
            recency=state.callback_recency,
            intel_verified=memory.last_intel_verified if memory is not None else False,
            last_verdict_code=memory.last_verdict_code if memory is not None else None,
        )

        session = CallSession(
            session_id=session_id,
            chapter=chapter,
            story=story,
            state=state,
            client_type=client_type,
            caller_memory=memory,
        )
        session.last_activity = session.started_at + (len(opening.split()) / 2.5)
        session.conversation_history.append({"role": "assistant", "content": opening})
        return session

    def _resolve_chapter(self, chapter_id: str | None) -> ChapterProfile:
        if chapter_id:
            try:
                return self.chapters.get(chapter_id)
            except KeyError:
                pass
        return self.chapters.default_chapter()

    async def start_session(self, session: CallSession, sink: RelaySink) -> None:
        """Register session, emit initial UI state, and start background timers."""
        if not await self.registry.register(session):
            raise SessionLimitError("global concurrency cap reached")
        await self.broadcast_state(session)
        if session.conversation_history:
            await self.broadcast_transcript(
                session,
                role="npc",
                text=session.conversation_history[0]["content"],
                tactic=session.state.active_tactic.value,
            )
        session.timer_task = asyncio.create_task(self._timer_loop(session, sink))
        session.idle_task = asyncio.create_task(self._idle_loop(session, sink))

    async def submit_utterance(
        self, session: CallSession, sink: RelaySink, utterance: str
    ) -> None:
        """Cancel any superseded turn task and launch the next turn."""
        await self.cancel_tasks(session, turn_only=True)
        session.turn_ctx = TurnContext()
        task = asyncio.create_task(self.process_turn(session, sink, utterance))
        session.turn_ctx.active_llm_task = task

    async def process_turn(
        self, session: CallSession, sink: RelaySink, utterance: str
    ) -> None:
        """Run Fast streaming reply + concurrent Slow evaluator for one turn."""
        ctx = session.turn_ctx
        async with session.state_lock:
            state = session.state.model_copy(
                update={"turn_count": session.state.turn_count + 1}
            )
            session.state = state
            eval_turn = state.turn_count
            previous_state = state.model_copy(deep=True)

        session.touch()
        session.conversation_history.append({"role": "user", "content": utterance})
        await self.broadcast_transcript(session, role="caller", text=utterance)

        if state.is_terminal or state.active_tactic in TERMINAL_TACTICS:
            await self.hangup(session, sink)
            return

        turn_started = time.perf_counter()
        eval_task = asyncio.create_task(
            self._run_evaluator(session, utterance, previous_state, eval_turn)
        )
        ctx.eval_task = eval_task
        session.pending_evals.add(eval_task)
        eval_task.add_done_callback(session.pending_evals.discard)

        config = session.chapter.difficulty_config(state.difficulty)
        max_comp_gain, max_susp_gain, max_pat_loss = max_turn_bounds(config)
        near_terminal = (
            state.compliance + max_comp_gain >= config.win_threshold
            or state.suspicion + max_susp_gain >= 1.0
            or state.patience - max_pat_loss <= 0.0
        )
        # Bounded perceive-then-speak: wait briefly for the current turn's read (longer near terminal).
        wait_sec = 1.2 if near_terminal else max(0.0, self.eval_wait_ms / 1000.0)
        if wait_sec > 0:
            with contextlib.suppress(asyncio.TimeoutError, Exception):
                await asyncio.wait_for(asyncio.shield(eval_task), timeout=wait_sec)
        if session.state.is_terminal and not session.closing:
            await self.hangup(session, sink)
            return

        ctx.assistant_msg_index = len(session.conversation_history)
        session.conversation_history.append({"role": "assistant", "content": ""})

        messages = build_fast_messages(
            session.state,
            session.chapter,
            session.conversation_history,
            caller_memory=session.caller_memory,
            story=session.story,
        )

        was_asking_name = session.state.should_ask_name
        first_token_ms: int | None = None
        stream_succeeded = False
        try:
            first_token_ms = await self._stream_messages(
                session, sink, messages, turn_started
            )
            stream_succeeded = not ctx.abort_stream.is_set() and not session.closing
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Fast-path stream failed for %s", session.call_sid)
            if not ctx.abort_stream.is_set() and not session.closing:
                fallback = tactic_fallback_line(
                    session.chapter, session.state.active_tactic
                )
                await self._send_text(session, sink, fallback, last=True, lang="multi")
                self._set_assistant_text(session, fallback)
                await self.broadcast_transcript(
                    session,
                    role="npc",
                    text=fallback,
                    tactic=session.state.active_tactic.value,
                )

        if stream_succeeded:
            updates: dict[str, Any] = {}
            if was_asking_name:
                updates["asked_name_this_call"] = True
                updates["should_ask_name"] = False
            idx = ctx.assistant_msg_index
            assistant_text = (
                session.conversation_history[idx]["content"]
                if idx is not None and 0 <= idx < len(session.conversation_history)
                else ""
            )
            active_name = session.state.known_name or session.state.session_given_name
            if not active_name:
                intro_match = _INTRO_NAME_RE.search(utterance)
                if intro_match:
                    active_name = sanitize_caller_name(
                        intro_match.group(1),
                        banned_phrases=session.chapter.persona.banned_phrases,
                        npc_codename=session.chapter.npc_codename,
                    )
                    if active_name:
                        updates["session_given_name"] = active_name
            if (
                active_name
                and assistant_text
                and re.search(rf"\b{re.escape(active_name)}\b", assistant_text, re.IGNORECASE)
            ):
                updates["last_name_used_turn"] = session.state.turn_count
            if assistant_text and session.state.active_tactic is not TacticID.RELEASE_INTEL:
                banned_hits = find_banned_phrases(
                    assistant_text, session.chapter.persona.banned_phrases
                )
                if banned_hits:
                    logger.warning(
                        "Banned phrase detected in NPC reply for %s: %s",
                        session.call_sid,
                        banned_hits,
                    )
            if updates:
                async with session.state_lock:
                    session.state = session.state.model_copy(update=updates)

        with contextlib.suppress(Exception):
            await eval_task

        if self.on_turn_metrics is not None:
            self.on_turn_metrics(
                {
                    "call_sid": session.call_sid,
                    "chapter_id": session.chapter.chapter_id,
                    "turn": eval_turn,
                    "first_ws_text_ms": first_token_ms,
                    "turn_total_ms": int((time.perf_counter() - turn_started) * 1000),
                }
            )

        if session.state.is_terminal and not session.closing:
            await self.hangup(session, sink)

    async def _stream_messages(
        self,
        session: CallSession,
        sink: RelaySink,
        messages: list[dict[str, str]],
        turn_started: float,
    ) -> int | None:
        ctx = session.turn_ctx
        enforce_limit = session.state.active_tactic is not TacticID.RELEASE_INTEL
        sanitizer = StreamingSanitizer(enforce_word_limit=enforce_limit)
        first_chunk = True
        first_token_ms: int | None = None

        async for token in self.llm.stream_reply(messages):
            if ctx.abort_stream.is_set() or session.closing:
                return first_token_ms
            emitted = sanitizer.feed(token)
            if emitted:
                if first_token_ms is None:
                    first_token_ms = int((time.perf_counter() - turn_started) * 1000)
                await self._send_text(
                    session,
                    sink,
                    emitted,
                    last=False,
                    lang="multi" if first_chunk else None,
                )
                first_chunk = False
                self._set_assistant_text(session, sanitizer.text)
            if sanitizer.closed:
                break

        if ctx.abort_stream.is_set() or session.closing:
            return first_token_ms

        tail = sanitizer.flush()
        if tail:
            if first_token_ms is None:
                first_token_ms = int((time.perf_counter() - turn_started) * 1000)
            await self._send_text(
                session,
                sink,
                tail,
                last=False,
                lang="multi" if first_chunk else None,
            )
            first_chunk = False
            self._set_assistant_text(session, sanitizer.text)

        if first_chunk:
            fallback = tactic_fallback_line(
                session.chapter, session.state.active_tactic
            )
            await self.broadcast_transcript(
                session,
                role="npc",
                text=fallback,
                tactic=session.state.active_tactic.value,
            )
            await self._send_text(session, sink, fallback, last=True, lang="multi")
            self._set_assistant_text(session, fallback)
        else:
            if not ctx.abort_stream.is_set() and not session.closing:
                masked = (
                    "[ARTIFACT TRANSMITTED — LISTEN AND DECRYPT BELOW]"
                    if session.state.active_tactic is TacticID.RELEASE_INTEL
                    else sanitizer.text
                )
                await self.broadcast_transcript(
                    session,
                    role="npc",
                    text=masked,
                    tactic=session.state.active_tactic.value,
                )
            await self._send_text(session, sink, "", last=True)

        return first_token_ms

    @staticmethod
    def _set_assistant_text(session: CallSession, text: str) -> None:
        index = session.turn_ctx.assistant_msg_index
        history = session.conversation_history
        if index is not None and 0 <= index < len(history):
            history[index]["content"] = text.strip()

    async def _run_evaluator(
        self,
        session: CallSession,
        transcript: str,
        previous_state: StateVector,
        eval_turn: int,
    ) -> None:
        burst = session.interrupted_broker
        messages = build_slow_messages(
            previous_state=previous_state,
            caller_transcript=transcript,
            elapsed_sec=session.elapsed_sec,
            recent_history=session.conversation_history,
            interrupted_broker=burst,
            chapter=session.chapter,
            story=session.story,
            returning_context=session.caller_memory,
        )
        session.interrupted_broker = False
        if burst:
            async with session.state_lock:
                session.state = session.state.model_copy(
                    update={"interrupted_burst_occurred": True}
                )
        try:
            evaluation = await self.llm.evaluate_turn(messages)
        except Exception:
            logger.exception(
                "Slow-path evaluator failed for %s", session.call_sid
            )
            evaluation = failed_evaluation()
        await self.apply_evaluation(session, eval_turn, evaluation)

    async def apply_evaluation(
        self, session: CallSession, eval_turn: int, evaluation: EvaluatorOutput
    ) -> None:
        """Apply deterministic math under state_lock, guarding against stale turns."""
        released = False
        stale = False
        async with session.state_lock:
            state = session.state
            if eval_turn < state.turn_count - 1:
                stale = True
                merged_entries = merge_memory_entries(
                    state.memory_entries,
                    evaluation.memory_updates,
                    eval_turn,
                    asr_low=evaluation.signals.asr_clarity < 0.45,
                )
                session.state = state.model_copy(
                    update={
                        "memory_entries": merged_entries,
                        "memory_flags": project_memory_flags(merged_entries),
                    }
                )
                logger.info(
                    "Discarding stale evaluator turn %s (current %s) for %s",
                    eval_turn,
                    state.turn_count,
                    state.call_sid,
                )
            else:
                session.state = apply_turn(
                    state,
                    evaluation,
                    session.chapter,
                    returning_context=session.caller_memory,
                )
            released = session.state.intel_released
            # US PSTN fallback: auto-arm spoken 4-digit escrow PIN once terms clear & trust is near threshold.
            pstn_pin_prompt: str | None = None
            if (
                not stale
                and session.client_type is ClientType.US_PSTN
                and session.state.call_status is CallStatus.ACTIVE
                and session.state.settlement_status == "TERMS_AGREED"
                and session.state.market_clearing_price_usd > 0
                and session.state.compliance
                >= session.chapter.difficulty_config(session.state.difficulty).win_threshold - 0.10
            ):
                ref_short, pin = mint_escrow_credentials()
                session.state = session.state.model_copy(
                    update={
                        "settlement_status": "ESCROW_STAGED",
                        "escrow_staged_usd": session.state.required_earnest_usd,
                        "escrow_ref_short": ref_short,
                        "escrow_pin": pin,
                    }
                )
                pstn_pin_prompt = (
                    f"[VOICE ESCROW ARMED — REF {ref_short} · REPEAT PIN {pin} OR TAP #{pin}#]"
                )
            degraded_notice = (
                not stale
                and evaluation.evaluation_failed
                and session.state.consecutive_eval_failures == 3
            )

        if not stale and evaluation.evaluation_failed:
            await self.broadcast_transcript(
                session,
                role="system",
                text="[EVALUATOR UNAVAILABLE — TURN NOT SCORED]",
            )
            if degraded_notice:
                await self.broadcast_transcript(
                    session,
                    role="system",
                    text="[ANALYST DEGRADED — SCORING PAUSED; CHECK EVAL_MODEL]",
                )
        if pstn_pin_prompt:
            await self.broadcast_transcript(
                session,
                role="system",
                text=pstn_pin_prompt,
            )
        if released:
            await self.session_repo.set_intel_released(session.call_sid, True)
        await self.broadcast_state(session)

    async def handle_interrupt(
        self, session: CallSession, utterance_until_interrupt: str
    ) -> None:
        await self.barge_in.handle_interrupt(session, utterance_until_interrupt)
        spoken = utterance_until_interrupt.strip()
        notice = (
            f"{spoken} [INTERRUPTED BY CALLER]"
            if spoken
            else "[INTERRUPTED BY CALLER]"
        )
        await self.broadcast_transcript(session, role="system", text=notice)

    async def handle_dtmf(
        self, session: CallSession, sink: RelaySink, digit: str
    ) -> None:
        """In-character keypad easter eggs + #PIN# escrow verification (single or streamed)."""
        reactions = session.chapter.persona.dtmf_reactions
        clean = digit.strip()
        # Incremental #PIN# buffering while escrow is staged:
        if session.state.settlement_status == "ESCROW_STAGED":
            if clean == "#" and session.dtmf_pin_buffer is None:
                session.dtmf_pin_buffer = ""
                return
            if session.dtmf_pin_buffer is not None:
                if clean.isdigit() and len(session.dtmf_pin_buffer) < 8:
                    session.dtmf_pin_buffer += clean
                    return
                if clean == "#":
                    clean = f"#{session.dtmf_pin_buffer}#"
                    session.dtmf_pin_buffer = None
                else:
                    session.dtmf_pin_buffer = None

        if clean.startswith("#") and clean.endswith("#") and len(clean) >= 6:
            entered = "".join(ch for ch in clean if ch.isdigit())
            won_now = False
            async with session.state_lock:
                if (
                    session.state.settlement_status == "ESCROW_STAGED"
                    and session.state.escrow_pin
                    and entered == session.state.escrow_pin
                ):
                    cfg = session.chapter.difficulty_config(session.state.difficulty)
                    if session.state.compliance >= cfg.win_threshold:
                        settled_price = (
                            session.state.committed_offer_usd
                            or session.state.quoted_offer_usd
                        )
                        eff_pct, grade = compute_deal_grade(
                            settled_price_usd=settled_price,
                            market_clearing_price_usd=session.state.market_clearing_price_usd,
                            caller_budget_cap_usd=session.state.caller_budget_cap_usd,
                        )
                        session.state = session.state.model_copy(
                            update={
                                "settlement_status": "SETTLED",
                                "call_status": CallStatus.WON,
                                "active_tactic": TacticID.RELEASE_INTEL,
                                "intel_released": True,
                                "tactic_history": [
                                    *session.state.tactic_history,
                                    TacticID.RELEASE_INTEL,
                                ],
                                "deal_efficiency_pct": eff_pct,
                                "deal_grade": grade,
                            }
                        )
                        won_now = True
                    else:
                        session.state = session.state.model_copy(
                            update={"settlement_status": "PAYMENT_VERIFIED"}
                        )
                    line = "Release code confirmed. Escrow cleared."
                else:
                    line = "That release code doesn't match what's staged."
            await self.broadcast_transcript(
                session, role="system", text=f"[DTMF PIN] {line}"
            )
            await self.broadcast_state(session)
            if won_now:
                await self.hangup(session, sink)
            else:
                await self._send_text(session, sink, line, last=True, lang="multi")
            return

        if digit.isdigit():
            async with session.state_lock:
                session.state = session.state.model_copy(
                    update={"patience": clamp01(session.state.patience - 0.03)}
                )
            line = reactions.digit
        elif digit == "*":
            line = reactions.star.format(
                time_remaining_sec=session.state.time_remaining_sec
            )
        elif digit == "#":
            line = reactions.pound
        else:
            return

        await self._send_text(session, sink, line, last=True, lang="multi")
        await self.broadcast_transcript(
            session,
            role="npc",
            text=line,
            tactic=session.state.active_tactic.value,
        )
        await self.broadcast_state(session)

    async def hangup(
        self, session: CallSession, sink: RelaySink, *, line: str | None = None
    ) -> None:
        """Emit one uninterruptible final text frame followed by end_call."""
        if session.terminal_queued or session.session_ended:
            return

        session.terminal_queued = True
        session.closing = True

        async with session.state_lock:
            state = session.state
            if state.call_status is CallStatus.ACTIVE:
                state = state.model_copy(
                    update={
                        "call_status": CallStatus.LOST_PATIENCE,
                        "active_tactic": TacticID.TERMINATE_HANGUP,
                        "tactic_history": [
                            *state.tactic_history,
                            TacticID.TERMINATE_HANGUP,
                        ],
                    }
                )
                session.state = state

        await self.cancel_tasks(session)
        final_line = line or terminal_line(
            session.chapter, state.call_status, state.session_intel_sentence
        )

        await self._send_text(
            session,
            sink,
            final_line,
            last=True,
            lang="multi",
            interruptible=False,
            preemptible=False,
        )
        transcript_text = (
            "[ARTIFACT TRANSMITTED — LISTEN AND DECRYPT BELOW]"
            if state.call_status is CallStatus.WON
            else final_line
        )
        await self.broadcast_transcript(
            session,
            role="system" if state.call_status is CallStatus.WON else "npc",
            text=transcript_text,
            tactic=state.active_tactic.value,
        )
        handoff = {
            "chapter_id": session.chapter.chapter_id,
            "call_status": state.call_status.value,
            "difficulty": state.difficulty.value,
            "intel_released": state.intel_released,
        }
        async with session.send_lock:
            await sink.end_call(handoff)

        session.session_ended = True
        await self.persist_session(session)
        await self.broadcast_state(session, event="SESSION_ENDED")
        session.cleaned = True
        await self.registry.remove(session.call_sid)
        with contextlib.suppress(Exception):
            await sink.close()

    async def cleanup(self, session: CallSession) -> None:
        """Cancel watchers, persist final state, and leave the registry."""
        if session.cleaned:
            return
        session.cleaned = True
        session.closing = True
        session.session_ended = True
        await self.cancel_tasks(session)
        await self.persist_session(session)
        await self.broadcast_state(session, event="SESSION_ENDED")
        await self.registry.remove(session.call_sid)

    async def persist_session(self, session: CallSession) -> None:
        if session.persisted:
            return
        session.persisted = True
        state = session.state
        try:
            await self.session_repo.set_intel_released(
                session.call_sid, state.intel_released
            )
            await self.session_repo.finalize_session(
                session.call_sid,
                call_status=state.call_status.value,
                final_state=state.model_dump(mode="json"),
                duration_sec=session.elapsed_sec,
                intel_released=state.intel_released,
            )
            if state.call_status is not CallStatus.ACTIVE and (
                session.story is None or session.story.source != "custom"
            ):
                now_iso = datetime.now(UTC).isoformat()
                weaknesses = [
                    f"{e.key}: {e.value}"
                    for e in state.memory_entries
                    if e.kind is MemoryKind.TELL
                ][-5:]
                if state.last_contradiction_detail:
                    weaknesses.append(state.last_contradiction_detail)

                aliases_to_record: list[str] = []
                if state.name_mismatch_detected and state.name_mismatch_value:
                    aliases_to_record.append(state.name_mismatch_value)

                await self.memory_repo.update_caller_memory(
                    session.caller_id,
                    session.chapter.memory_scope_key(session.story),
                    outcome=state.call_status.value,
                    difficulty=state.difficulty.value,
                    aliases=aliases_to_record,
                    weaknesses=weaknesses,
                    last_call_sid=session.call_sid,
                    last_story_id=state.session_story_id,
                    last_lead_id=state.session_lead_id,
                    clear_verdict=True,
                    last_intel_released=state.intel_released,
                    last_call_ended_at=now_iso,
                    increment_wins=(state.call_status is CallStatus.WON),
                )

                rel_delta = compute_relationship_delta(
                    state,
                    state.difficulty,
                    custom_story=False,
                    interrupted_burst=state.interrupted_burst_occurred,
                )
                session.relationship_delta = rel_delta
                session.name_remembered_this_call = bool(
                    state.session_given_name
                    and not state.known_name
                    and not state.name_mismatch_detected
                )
                if self.relationship_repo is not None:
                    updated_rel = await self.relationship_repo.update_relationship(
                        session.caller_id,
                        session.chapter.chapter_id,
                        outcome=state.call_status.value,
                        known_name=(
                            state.session_given_name
                            if not state.name_mismatch_detected
                            else None
                        ),
                        aliases=aliases_to_record,
                        score_delta=rel_delta,
                        last_call_sid=session.call_sid,
                        last_story_id=state.session_story_id,
                        last_call_ended_at=now_iso,
                        clear_verdict=True,
                    )
                    session.relationship_stage_after = updated_rel.relationship_stage.value
                else:
                    session.relationship_stage_after = RelationshipStage.STRANGER.value
        except Exception:
            logger.exception("Failed to persist session %s", session.call_sid)

    async def broadcast_state(
        self, session: CallSession, event: str = "STATE_UPDATE"
    ) -> None:
        resolved_event: Literal["STATE_UPDATE", "SESSION_ENDED"] = (
            "SESSION_ENDED" if event == "SESSION_ENDED" else "STATE_UPDATE"
        )
        loss_fallout = (
            session.chapter.loss_fallout_line(
                session.state.call_status.value, story=session.story
            )
            if resolved_event == "SESSION_ENDED"
            and session.state.call_status not in (CallStatus.ACTIVE, CallStatus.WON)
            else None
        )
        payload = session.state.to_ui_event(
            resolved_event,
            loss_fallout=loss_fallout,
            relationship_delta=session.relationship_delta,
            relationship_stage_after=session.relationship_stage_after,
            name_remembered_this_call=session.name_remembered_this_call,
        ).model_dump(mode="json")
        await self.ui_bus.broadcast(session.caller_id, payload)
        session.last_ui_broadcast = asyncio.get_running_loop().time()

    async def broadcast_transcript(
        self,
        session: CallSession,
        *,
        role: Literal["caller", "npc", "system"],
        text: str,
        tactic: str | None = None,
    ) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        await self.ui_bus.broadcast(
            session.caller_id,
            {
                "event": "TRANSCRIPT",
                "role": role,
                "text": cleaned,
                "tactic": tactic or session.state.active_tactic.value,
            },
        )

    async def _send_text(
        self,
        session: CallSession,
        sink: RelaySink,
        token: str,
        *,
        last: bool,
        lang: str | None = None,
        interruptible: bool = True,
        preemptible: bool = True,
    ) -> None:
        if not last and not token:
            return
        async with session.send_lock:
            await sink.send_text(
                token,
                last=last,
                lang=lang,
                interruptible=interruptible,
                preemptible=preemptible,
            )

    async def _timer_loop(self, session: CallSession, sink: RelaySink) -> None:
        async def on_tick() -> None:
            now = asyncio.get_running_loop().time()
            due = (
                session.state.time_remaining_sec <= UI_FAST_WINDOW_SEC
                and now - session.last_ui_broadcast >= UI_FAST_TICK_SECONDS
            ) or now - session.last_ui_broadcast >= UI_TICK_SECONDS
            if due:
                await self.broadcast_state(session)

        async def on_expire() -> None:
            await self.hangup(session, sink)

        timer = AuctionTimer(session, on_tick=on_tick, on_expire=on_expire)
        await timer.run()

    async def _idle_loop(self, session: CallSession, sink: RelaySink) -> None:
        async def on_warn() -> None:
            if session.closing or session.session_ended:
                return
            await self._send_text(
                session,
                sink,
                session.chapter.persona.idle_warning_line,
                last=True,
                lang="multi",
            )
            await self.broadcast_transcript(
                session,
                role="npc",
                text=session.chapter.persona.idle_warning_line,
                tactic=session.state.active_tactic.value,
            )

        async def on_hangup() -> None:
            async with session.state_lock:
                state = session.state
                if state.call_status is CallStatus.ACTIVE:
                    session.state = state.model_copy(
                        update={
                            "call_status": CallStatus.LOST_PATIENCE,
                            "active_tactic": TacticID.TERMINATE_HANGUP,
                            "tactic_history": [
                                *state.tactic_history,
                                TacticID.TERMINATE_HANGUP,
                            ],
                        }
                    )
            await self.hangup(session, sink)

        watcher = IdleSilenceWatcher(
            session,
            on_warn=on_warn,
            on_hangup=on_hangup,
            warn_sec=self.idle_warn_sec,
            hangup_sec=self.idle_hangup_sec,
        )
        await watcher.run()

    async def cancel_tasks(
        self, session: CallSession, *, turn_only: bool = False
    ) -> None:
        current = asyncio.current_task()
        ctx = session.turn_ctx
        pending: list[asyncio.Task[None] | None] = [ctx.active_llm_task]
        if not turn_only:
            pending.extend([session.timer_task, session.idle_task])
            pending.extend(session.pending_evals)
        for task in pending:
            if task is None or task is current or task.done():
                continue
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
