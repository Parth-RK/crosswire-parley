"""Deterministic 5-step barge-in interrupt & history truncation."""

from __future__ import annotations

import asyncio
import contextlib

from app.application.services.call_session import CallSession

INTERRUPTED_SUFFIX = " [INTERRUPTED BY CALLER]"


class BargeInHandler:
    """Abort active TTS streaming and reconcile history to heard speech."""

    async def handle_interrupt(
        self, session: CallSession, utterance_until_interrupt: str
    ) -> None:
        ctx = session.turn_ctx
        ctx.abort_stream.set()

        task = ctx.active_llm_task
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

        spoken = utterance_until_interrupt.strip()
        history = session.conversation_history
        index = ctx.assistant_msg_index
        if index is not None and 0 <= index < len(history):
            if spoken:
                history[index]["content"] = f"{spoken}{INTERRUPTED_SUFFIX}"
            else:
                history.pop(index)

        ctx.assistant_msg_index = None
        session.record_interrupt()
