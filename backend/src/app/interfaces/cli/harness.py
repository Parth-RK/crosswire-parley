"""Milestone 1 interactive local CLI simulator ($0 Twilio spend).

Reuses the exact same TurnOrchestrator and AppContainer as the live WebSocket
server, swapping only WebSocketRelaySink for TerminalRelaySink.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from typing import Any
from uuid import uuid4

from app.application.ports.llm import LLMGateway
from app.application.services.turn_orchestrator import TurnOrchestrator
from app.bootstrap.config import Settings
from app.bootstrap.container import AppContainer
from app.domain.models.state import CallStatus, ClientType, Difficulty, StateVector
from app.domain.services.psych_engine import tick
from app.interfaces.cli.adversarial import ADVERSARIAL_PERSONAS, OfflineLLMGateway


class TerminalRelaySink:
    """RelaySink adapter writing NPC speech directly to stdout."""

    def __init__(self) -> None:
        self._line_open = False

    async def send_text(
        self,
        token: str,
        *,
        last: bool,
        lang: str | None = None,
        interruptible: bool = True,
        preemptible: bool = True,
    ) -> None:
        if not self._line_open:
            print("  NPC: ", end="", flush=True)
            self._line_open = True
        if token:
            print(token, end="", flush=True)
        if last:
            print()
            self._line_open = False

    async def end_call(self, handoff_data: dict[str, Any]) -> None:
        print(f"  [END] {handoff_data}")

    async def close(self) -> None:
        self._line_open = False


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Crosswire Parley — zero-cost CLI harness"
    )
    parser.add_argument("--chapter", default="the_broker", help="Chapter ID from /chapters")
    parser.add_argument(
        "--difficulty",
        choices=[difficulty.value for difficulty in Difficulty],
        default=Difficulty.MEDIUM.value,
    )
    parser.add_argument("--caller-id", default=None, help="Reuse an ID to test memory")
    parser.add_argument(
        "--turn-seconds",
        type=int,
        default=15,
        help="Simulated auction burn per turn",
    )
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument(
        "--adversarial", action="store_true", help="Run the 5 red-team personas"
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Deterministic replies, no LLM API calls",
    )
    parser.add_argument("--db", default=None, help="Override SQLITE_PATH")
    return parser.parse_args(argv)


def _state_line(state: StateVector) -> str:
    return (
        f"[{state.time_remaining_sec:>3}s] "
        f"comp={state.compliance:.2f} susp={state.suspicion:.2f} "
        f"pat={state.patience:.2f} lev={state.leverage_exposed:.2f} "
        f"tactic={state.active_tactic.value}"
    )


async def run_call(
    *,
    title: str,
    script: list[str] | None,
    chapter_id: str,
    difficulty: Difficulty,
    caller_id: str,
    orchestrator: TurnOrchestrator,
    turn_seconds: int,
    max_turns: int,
) -> StateVector:
    call_sid = f"CLI-{uuid4().hex[:12]}"
    session = await orchestrator.bootstrap_session(
        call_sid=call_sid,
        session_id=f"CLI-SESS-{uuid4().hex[:8]}",
        caller_id=caller_id,
        chapter_id=chapter_id,
        difficulty=difficulty,
        client_type=ClientType.BROWSER_SDK,
    )
    await orchestrator.registry.register(session)
    sink = TerminalRelaySink()

    print("=" * 78)
    print(f" {title} | {session.chapter.title} ({difficulty.value}) | caller={caller_id}")
    print("=" * 78)
    print(f"  Opening: {session.conversation_history[0]['content']}")
    print(f"  Artifact (secret): {session.state.session_intel_sentence}")
    print(f"  {_state_line(session.state)}")

    started = time.monotonic()
    active_script = list(script or [])
    turn = 0

    try:
        while not session.state.is_terminal and turn < max_turns and not session.session_ended:
            if active_script:
                utterance = active_script.pop(0)
                print(f"\n  You: {utterance}")
            elif script is not None:
                if not script:
                    break
                utterance = script[-1]
                print(f"\n  You: {utterance}")
            else:
                try:
                    utterance = input("\n  You: ").strip()
                except EOFError:
                    utterance = ""
                if utterance.lower() in {"quit", "exit"}:
                    break
                if not utterance:
                    utterance = "I'm still here. Make me an offer."

            turn += 1
            await orchestrator.process_turn(session, sink, utterance)
            print(f"  {_state_line(session.state)}")

            if session.state.call_status is not CallStatus.ACTIVE:
                break

            async with session.state_lock:
                session.state = tick(session.state, max(1, turn_seconds))
            if session.state.is_terminal:
                await orchestrator.hangup(session, sink)
                break
    finally:
        await orchestrator.cleanup(session)

    elapsed = int(time.monotonic() - started)
    print("\n" + "-" * 78)
    print(
        f"  RESULT: {session.state.call_status.value} | {elapsed}s | flags={session.state.memory_flags}"
    )
    if session.state.call_status is CallStatus.WON:
        print(f"  ARTIFACT: {session.state.session_intel_sentence}")
    print("-" * 78 + "\n")
    return session.state


async def _async_main(args: argparse.Namespace) -> int:
    settings = Settings()
    if args.db:
        from pathlib import Path

        settings = settings.model_copy(update={"sqlite_path": Path(args.db)})

    has_key = any(
        [settings.gemini_api_key, settings.openai_api_key, settings.anthropic_api_key]
    ) or settings.fast_model.startswith(("ollama/", "ollama_chat/"))
    use_llm = not args.offline and has_key
    if not use_llm and not args.offline:
        print("No LLM key configured; falling back to --offline deterministic replies.")

    container = await AppContainer.create(settings)
    try:
        chapter = container.chapters.get(args.chapter)
        llm: LLMGateway = (
            container.llm if use_llm else OfflineLLMGateway(chapter)
        )
        cli_orchestrator = TurnOrchestrator(
            llm=llm,
            chapters=container.chapters,
            session_repo=container.session_repo,
            memory_repo=container.memory_repo,
            registry=container.registry,
            ui_bus=container.ui_hub,
            idle_warn_sec=settings.idle_silence_warn_sec,
            idle_hangup_sec=settings.idle_silence_hangup_sec,
            pstn_max_duration_sec=settings.pstn_max_duration_sec,
            eval_wait_ms=settings.eval_wait_ms,
        )

        if args.adversarial:
            for title, script, difficulty in ADVERSARIAL_PERSONAS:
                await run_call(
                    title=title,
                    script=script,
                    chapter_id=chapter.chapter_id,
                    difficulty=difficulty,
                    caller_id=f"cli-adversarial-{uuid4().hex[:6]}",
                    orchestrator=cli_orchestrator,
                    turn_seconds=args.turn_seconds,
                    max_turns=max(len(script) + 3, 6),
                )
        else:
            await run_call(
                title="Interactive Call",
                script=None,
                chapter_id=chapter.chapter_id,
                difficulty=Difficulty(args.difficulty),
                caller_id=args.caller_id or f"cli-{uuid4().hex[:8]}",
                orchestrator=cli_orchestrator,
                turn_seconds=args.turn_seconds,
                max_turns=args.max_turns,
            )
    finally:
        await container.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except ValueError:
            pass
    args = parse_args(argv)
    try:
        return asyncio.run(_async_main(args))
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
