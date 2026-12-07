"""T1-BARGE-01/02 — deterministic barge-in interrupt & history truncation."""

from __future__ import annotations

import asyncio

import pytest
from tests.conftest import (
    InMemoryChapterCatalog,
    InMemoryMemoryRepo,
    InMemoryRelaySink,
    InMemorySessionRepo,
    InMemoryUIEventBus,
    SlowStreamLLMGateway,
)

from app.application.services.call_session import SessionRegistry
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import ClientType, Difficulty


async def _make_slow_orchestrator(broker_profile: ChapterProfile):
    orchestrator = TurnOrchestrator(
        llm=SlowStreamLLMGateway(),
        chapters=InMemoryChapterCatalog([broker_profile]),
        session_repo=InMemorySessionRepo(),
        memory_repo=InMemoryMemoryRepo(),
        registry=SessionRegistry(max_concurrent=3),
        ui_bus=InMemoryUIEventBus(),
    )
    session = await orchestrator.bootstrap_session(
        call_sid="CA-BARGE",
        session_id="VX-BARGE",
        caller_id="browser-barge",
        chapter_id="the_broker",
        difficulty=Difficulty.MEDIUM,
        client_type=ClientType.BROWSER_SDK,
    )
    sink = InMemoryRelaySink()
    return orchestrator, session, sink


async def test_barge_in_truncates_history_to_spoken_text(
    broker_profile: ChapterProfile,
) -> None:
    orchestrator, session, sink = await _make_slow_orchestrator(broker_profile)

    task = asyncio.create_task(
        orchestrator.process_turn(session, sink, "Say something.")
    )
    session.turn_ctx.active_llm_task = task
    await asyncio.wait_for(sink.first_text.wait(), timeout=2)

    await orchestrator.handle_interrupt(session, "You probably think")
    with pytest.raises(asyncio.CancelledError):
        await task

    assistant_messages = [
        msg for msg in session.conversation_history if msg["role"] == "assistant"
    ]
    assert assistant_messages[-1]["content"] == (
        "You probably think [INTERRUPTED BY CALLER]"
    )

    frame_count = len(sink.sent)
    await asyncio.sleep(0.05)
    assert len(sink.sent) == frame_count


async def test_empty_barge_in_removes_unplayed_assistant_message(
    broker_profile: ChapterProfile,
) -> None:
    orchestrator, session, sink = await _make_slow_orchestrator(broker_profile)

    task = asyncio.create_task(
        orchestrator.process_turn(session, sink, "Say something.")
    )
    session.turn_ctx.active_llm_task = task
    await asyncio.wait_for(sink.first_text.wait(), timeout=2)

    await orchestrator.handle_interrupt(session, "")
    with pytest.raises(asyncio.CancelledError):
        await task

    assistant_messages = [
        msg for msg in session.conversation_history if msg["role"] == "assistant"
    ]
    assert len(assistant_messages) == 1
    assert (
        assistant_messages[0]["content"]
        == broker_profile.difficulty_config(Difficulty.MEDIUM).opening_line
    )
