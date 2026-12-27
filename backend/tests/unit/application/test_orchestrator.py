"""T1-RACE-01 + Fast/Slow prompt & orchestrator tests."""

from __future__ import annotations

import pytest
from tests.conftest import (
    FakeLLMGateway,
    InMemoryChapterCatalog,
    InMemoryMemoryRepo,
    InMemoryRelaySink,
    InMemorySessionRepo,
    InMemoryUIEventBus,
)

from app.application.prompts.eval_prompt import build_slow_messages
from app.application.prompts.fast_prompt import (
    build_fast_messages,
    build_fast_system_prompt,
    terminal_line,
)
from app.application.services.call_session import SessionRegistry
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.domain.models.chapter import ChapterProfile
from app.domain.models.evaluation import (
    CallerTone,
    ConflictKind,
    EvaluatorOutput,
    MemoryKind,
    MemoryUpdate,
    MoveType,
    SituationalSignals,
)
from app.domain.models.state import (
    CallStatus,
    ClientType,
    Difficulty,
    MemoryEntry,
    TacticID,
)
from app.domain.services.psych_engine import new_state


async def test_stale_evaluator_merges_only_memory_flags(
    broker_profile: ChapterProfile,
) -> None:
    ui_bus = InMemoryUIEventBus()
    orchestrator = TurnOrchestrator(
        llm=FakeLLMGateway(),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-RACE",
        session_id="VX-RACE",
        caller_id="browser-race",
        chapter_id="the_broker",
        difficulty=Difficulty.MEDIUM,
        client_type=ClientType.BROWSER_SDK,
    )
    session.state = session.state.model_copy(update={"turn_count": 5})
    before = session.state.model_copy(deep=True)

    stale = EvaluatorOutput(
        primary_move=MoveType.HOSTILE_OR_INJECT,
        caller_tone=CallerTone.HOSTILE,
        conflict_kind=ConflictKind.HARD_FACT_LIE,
        conflict_severity=0.9,
        conflict_detail="late lie",
        memory_updates=[
            MemoryUpdate(kind=MemoryKind.FACT, key="late_fact", value="late_value")
        ],
    )
    await orchestrator.apply_evaluation(session, eval_turn=3, evaluation=stale)

    assert session.state.compliance == before.compliance
    assert session.state.suspicion == before.suspicion
    assert session.state.patience == before.patience
    assert session.state.leverage_exposed == before.leverage_exposed
    assert "late_fact=late_value" in session.state.memory_flags
    assert session.state.caller_lies_detected == before.caller_lies_detected


@pytest.mark.parametrize(
    ("status", "tactic", "expected_fragment"),
    [
        ("LOST_SUSPICION", "TERMINATE_HANGUP", "wearing a wire"),
        ("LOST_PATIENCE", "TERMINATE_HANGUP", "wasting my air"),
        ("LOST_SOLD_TO_RIVAL", "TERMINATE_SOLD", "Line two just wired the cash"),
        ("WON", "RELEASE_INTEL", "The red ledger"),
    ],
)
async def test_terminal_frames_are_uninterruptible(
    broker_profile: ChapterProfile,
    status: str,
    tactic: str,
    expected_fragment: str,
) -> None:
    ui_bus = InMemoryUIEventBus()
    orchestrator = TurnOrchestrator(
        llm=FakeLLMGateway(),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
    )
    session = await orchestrator.bootstrap_session(
        call_sid=f"CA-TERM-{status}",
        session_id=f"VX-{status}",
        caller_id=f"browser-{status}",
        chapter_id="the_broker",
        difficulty=Difficulty.EASY,
        client_type=ClientType.BROWSER_SDK,
    )
    session.state = session.state.model_copy(
        update={
            "call_status": CallStatus(status),
            "active_tactic": TacticID(tactic),
            "session_intel_sentence": "The red ledger is buried under Pier Nine at midnight.",
        }
    )
    sink = InMemoryRelaySink()
    await orchestrator.hangup(session, sink)

    text_frames = [frame for frame in sink.sent if frame.get("type") == "text"]
    assert text_frames
    final = text_frames[-1]
    assert final["last"] is True
    assert final["interruptible"] is False
    assert final["preemptible"] is False
    assert expected_fragment in final["token"]
    assert sink.sent[-1]["type"] == "end"
    assert sink.closed is True

    ended_events = [
        payload
        for _, payload in ui_bus.events
        if payload.get("event") == "SESSION_ENDED"
    ]
    assert ended_events
    if status == "WON":
        assert ended_events[-1]["loss_fallout"] is None
    else:
        assert ended_events[-1]["loss_fallout"] == broker_profile.loss_fallout_line(
            status, story=broker_profile.default_story()
        )


def test_fast_and_slow_prompts_hydrate_from_chapter(
    broker_profile: ChapterProfile,
) -> None:
    state = new_state(
        call_sid="CA-PROMPT",
        caller_id="browser-prompt",
        chapter=broker_profile,
        difficulty=Difficulty.HARD,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    ).model_copy(update={"active_tactic": TacticID.FINAL_TEST})

    prompt = build_fast_system_prompt(state, broker_profile)
    assert "The Broker" in prompt
    assert "Cold Eastern European" in prompt
    assert "Final Test" in prompt
    assert "FILE 09 // MERIDIAN CLEARING" in prompt
    assert "Layer 03 — The Wire" in prompt
    assert "win threshold" not in prompt.lower()
    assert state.session_intel_sentence not in prompt
    lead = broker_profile.resolve_lead(state.session_intel_sentence)
    assert lead is not None
    assert lead.epilogue not in prompt
    assert len(prompt.split()) < 450

    win_state = state.model_copy(update={"active_tactic": TacticID.RELEASE_INTEL})
    win_prompt = build_fast_system_prompt(win_state, broker_profile)
    assert state.session_intel_sentence in win_prompt

    history = [
        {"role": "user" if i % 2 else "assistant", "content": f"message {i}"}
        for i in range(20)
    ]
    messages = build_fast_messages(state, broker_profile, history)
    assert messages[0]["role"] == "system"
    assert len(messages) == 11

    slow = build_slow_messages(
        previous_state=state,
        caller_transcript="My partner Sarah is wiring the cash.",
        elapsed_sec=42,
        recent_history=[{"role": "assistant", "content": "Why should I trust you?"}],
        chapter=broker_profile,
    )
    assert slow[0]["role"] == "system"
    assert "CASE SCOPE:" in slow[1]["content"]
    assert "DOMAIN BOUNDARY:" in slow[1]["content"]
    assert "FIXED FACTS:" in slow[1]["content"]
    assert "OPEN TERMS:" in slow[1]["content"]
    assert "DIFFICULTY: HARD" in slow[1]["content"]
    assert "My partner Sarah" in slow[1]["content"]
    assert "The red ledger" in terminal_line(
        broker_profile, CallStatus.WON, state.session_intel_sentence
    )


async def test_near_terminal_turn_skips_fast_stream_and_masks_wiretap(
    broker_profile: ChapterProfile,
) -> None:
    win_eval = EvaluatorOutput(
        primary_move=MoveType.LEVERAGE_PLAY,
        caller_tone=CallerTone.CONFIDENT,
        signals=SituationalSignals(move_strength=0.9, credibility=0.9),
    )
    ui_bus = InMemoryUIEventBus()
    orchestrator = TurnOrchestrator(
        llm=FakeLLMGateway(tokens=("This should never stream.",), evaluation=win_eval),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-NEAR-WIN",
        session_id="VX-NEAR-WIN",
        caller_id="browser-near-win",
        chapter_id="the_broker",
        difficulty=Difficulty.EASY,
        client_type=ClientType.BROWSER_SDK,
    )
    win_threshold = broker_profile.difficulty_config(Difficulty.EASY).win_threshold
    session.state = session.state.model_copy(
        update={
            "compliance": win_threshold - 0.10,
            "settlement_status": "PAYMENT_VERIFIED",
        }
    )
    sink = InMemoryRelaySink()
    await orchestrator.process_turn(session, sink, "Wire is ready if you move now.")

    text_frames = [frame["token"] for frame in sink.sent if frame.get("type") == "text"]
    assert all("never stream" not in token for token in text_frames)
    assert session.state.call_status is CallStatus.WON
    assert any(session.state.session_intel_sentence in token for token in text_frames)

    transcripts = [
        payload for _, payload in ui_bus.events if payload.get("event") == "TRANSCRIPT"
    ]
    assert any("[ARTIFACT TRANSMITTED" in item["text"] for item in transcripts)
    assert all(
        session.state.session_intel_sentence not in item["text"] for item in transcripts
    )


async def test_barge_in_keeps_eval_running_and_resets_interrupt_flag(
    broker_profile: ChapterProfile,
) -> None:
    import asyncio

    from tests.conftest import SlowStreamLLMGateway

    class ScoringSlowLLM(SlowStreamLLMGateway):
        async def evaluate_turn(
            self, messages: list[dict[str, str]], *, max_tokens: int | None = None
        ) -> EvaluatorOutput:
            return EvaluatorOutput(
                primary_move=MoveType.LEVERAGE_PLAY,
                caller_tone=CallerTone.CONFIDENT,
                conflict_kind=ConflictKind.HARD_FACT_LIE,
                conflict_severity=0.9,
                conflict_fact_key="team_structure",
                conflict_detail="solo vs partner",
                memory_updates=[
                    MemoryUpdate(
                        kind=MemoryKind.FACT, key="team_structure", value="solo"
                    )
                ],
            )

    ui_bus = InMemoryUIEventBus()
    memory_repo = InMemoryMemoryRepo()
    orchestrator = TurnOrchestrator(
        llm=ScoringSlowLLM(),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=memory_repo,
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
        eval_wait_ms=0,
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-BARGE-SCORE",
        session_id="VX-BARGE-SCORE",
        caller_id="browser-barge-score",
        chapter_id="the_broker",
        difficulty=Difficulty.MEDIUM,
        client_type=ClientType.BROWSER_SDK,
    )
    session.state = session.state.model_copy(
        update={
            "memory_entries": [
                MemoryEntry(
                    kind=MemoryKind.FACT,
                    key="team_structure",
                    value="solo",
                    turn_recorded=1,
                )
            ]
        }
    )
    assert session.last_activity > session.started_at
    session.interrupted_broker = True
    start_suspicion = session.state.suspicion

    sink = InMemoryRelaySink()
    task = asyncio.create_task(
        orchestrator.process_turn(session, sink, "I'm wiring cash now.")
    )
    session.turn_ctx.active_llm_task = task
    await asyncio.wait_for(sink.first_text.wait(), timeout=2)

    await orchestrator.handle_interrupt(session, "You probably think")
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.sleep(0.05)
    assert session.state.suspicion > start_suspicion
    assert session.state.caller_lies_detected == 1
    assert session.state.last_contradiction_detail == "solo vs partner"
    assert session.interrupted_broker is False

    session.state = session.state.model_copy(
        update={"call_status": CallStatus.LOST_SUSPICION}
    )
    await orchestrator.persist_session(session)
    reloaded = await memory_repo.get_caller_memory("browser-barge-score", "the_broker")
    assert reloaded.exposed_weaknesses[-1] == "solo vs partner"

    humanized_fallback = broker_profile.returning_hook(
        "LOST_SUSPICION", "claimed_solo_operator"
    )
    assert humanized_fallback is not None
    assert "_" not in humanized_fallback
    assert "claimed solo operator" in humanized_fallback


async def test_easy_strong_leverage_jump_waits_for_eval_and_skips_double_reply(
    broker_profile: ChapterProfile,
) -> None:
    win_eval = EvaluatorOutput(
        primary_move=MoveType.LEVERAGE_PLAY,
        caller_tone=CallerTone.CONFIDENT,
        signals=SituationalSignals(move_strength=0.9, credibility=0.9),
    )
    orchestrator = TurnOrchestrator(
        llm=FakeLLMGateway(tokens=("This should never stream.",), evaluation=win_eval),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=InMemoryUIEventBus(),
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-EASY-JUMP",
        session_id="VX-EASY-JUMP",
        caller_id="browser-easy-jump",
        chapter_id="the_broker",
        difficulty=Difficulty.EASY,
        client_type=ClientType.BROWSER_SDK,
    )
    # 0.50 is 0.25 below win_threshold (0.75), outside the old 0.22 gate,
    # but EASY STRONG_LEVERAGE adds +0.28 in a single turn.
    session.state = session.state.model_copy(
        update={
            "compliance": 0.50,
            "settlement_status": "PAYMENT_VERIFIED",
        }
    )
    sink = InMemoryRelaySink()
    await orchestrator.process_turn(session, sink, "I hold your lever. Deal now.")

    text_frames = [frame["token"] for frame in sink.sent if frame.get("type") == "text"]
    assert all("never stream" not in token for token in text_frames)
    assert session.state.call_status is CallStatus.WON
    assert any(session.state.session_intel_sentence in token for token in text_frames)


async def test_evaluator_failure_applies_zero_deltas_and_emits_notice(
    broker_profile: ChapterProfile,
) -> None:
    class FailingEvalLLM(FakeLLMGateway):
        async def evaluate_turn(
            self, messages: list[dict[str, str]], *, max_tokens: int = 150
        ) -> EvaluatorOutput:
            raise RuntimeError("classifier down")

    ui_bus = InMemoryUIEventBus()
    orchestrator = TurnOrchestrator(
        llm=FailingEvalLLM(tokens=("Still waiting.",)),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-EVAL-FAIL",
        session_id="VX-EVAL-FAIL",
        caller_id="browser-eval-fail",
        chapter_id="the_broker",
        difficulty=Difficulty.MEDIUM,
        client_type=ClientType.BROWSER_SDK,
    )
    before = session.state.model_copy(deep=True)
    sink = InMemoryRelaySink()
    await orchestrator.process_turn(session, sink, "Concrete offer: eighty grand.")

    assert session.state.compliance == before.compliance
    assert session.state.suspicion == before.suspicion
    assert session.state.patience == before.patience
    assert session.state.leverage_exposed == before.leverage_exposed
    assert session.state.active_tactic == before.active_tactic

    state_events = [
        payload for _, payload in ui_bus.events if payload.get("event") == "STATE_UPDATE"
    ]
    assert state_events[-1]["evaluation_failed"] is True
    assert state_events[-1]["last_intent"] is None
    assert state_events[-1]["last_delta"] == {
        "compliance": 0.0,
        "suspicion": 0.0,
        "patience": 0.0,
        "leverage_exposed": 0.0,
    }
    transcripts = [
        payload for _, payload in ui_bus.events if payload.get("event") == "TRANSCRIPT"
    ]
    assert any("EVALUATOR UNAVAILABLE" in item["text"] for item in transcripts)


async def test_dtmf_reply_broadcasts_transcript(
    broker_profile: ChapterProfile,
) -> None:
    ui_bus = InMemoryUIEventBus()
    orchestrator = TurnOrchestrator(
        llm=FakeLLMGateway(),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=ui_bus,
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-DTMF-UI",
        session_id="VX-DTMF-UI",
        caller_id="browser-dtmf",
        chapter_id="the_broker",
        difficulty=Difficulty.MEDIUM,
        client_type=ClientType.BROWSER_SDK,
    )
    sink = InMemoryRelaySink()
    await orchestrator.handle_dtmf(session, sink, "*")

    transcripts = [
        payload for _, payload in ui_bus.events if payload.get("event") == "TRANSCRIPT"
    ]
    assert transcripts
    assert transcripts[-1]["role"] == "npc"
    assert str(session.state.time_remaining_sec) in transcripts[-1]["text"]
