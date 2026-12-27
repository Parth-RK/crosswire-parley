"""Per-call runtime state: CallSession, TurnContext, and SessionRegistry."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field

from app.domain.models.chapter import ChapterProfile, StoryPack
from app.domain.models.state import (
    CallStatus,
    ClientType,
    ReturningCallerContext,
    StateVector,
)

INTERRUPT_WINDOW_SEC = 30.0
INTERRUPT_BURST_LIMIT = 2


@dataclass(slots=True)
class TurnContext:
    """Mutable per-turn streaming state."""

    active_llm_task: asyncio.Task[None] | None = None
    eval_task: asyncio.Task[None] | None = None
    assistant_msg_index: int | None = None
    abort_stream: asyncio.Event = field(default_factory=asyncio.Event)


class CallSession:
    """One active voice session bound to a ChapterProfile."""

    def __init__(
        self,
        *,
        session_id: str,
        chapter: ChapterProfile,
        state: StateVector,
        client_type: ClientType,
        caller_memory: ReturningCallerContext | None = None,
        story: StoryPack | None = None,
    ) -> None:
        self.session_id = session_id
        self.chapter = chapter
        self.story = story
        self.state = state
        self.client_type = client_type
        self.caller_memory = caller_memory
        self.conversation_history: list[dict[str, str]] = []
        self.turn_ctx = TurnContext()

        self.state_lock = asyncio.Lock()
        self.send_lock = asyncio.Lock()

        self.timer_task: asyncio.Task[None] | None = None
        self.idle_task: asyncio.Task[None] | None = None
        self.pending_evals: set[asyncio.Task[None]] = set()

        self.closing = False
        self.session_ended = False
        self.terminal_queued = False
        self.interrupted_broker = False
        self.idle_warned = False
        self.cleaned = False
        self.persisted = False
        self.relationship_delta: float | None = None
        self.relationship_stage_after: str | None = None
        self.name_remembered_this_call = False
        self.dtmf_pin_buffer: str | None = None

        self.interrupt_times: deque[float] = deque()
        loop = asyncio.get_running_loop()
        self.started_at = loop.time()
        self.last_activity = self.started_at
        self.last_ui_broadcast = 0.0

    @property
    def call_sid(self) -> str:
        return self.state.call_sid

    @property
    def caller_id(self) -> str:
        return self.state.caller_id

    @property
    def is_active(self) -> bool:
        return (
            self.state.call_status is CallStatus.ACTIVE
            and not self.closing
            and not self.session_ended
        )

    @property
    def elapsed_sec(self) -> int:
        return int(asyncio.get_running_loop().time() - self.started_at)

    def touch(self) -> None:
        """Reset idle-silence tracking after a caller turn."""
        self.last_activity = asyncio.get_running_loop().time()
        self.idle_warned = False

    def record_interrupt(self) -> None:
        """Track barge-ins; more than two in 30s sets the evaluator penalty."""
        now = asyncio.get_running_loop().time()
        self.interrupt_times.append(now)
        while (
            self.interrupt_times
            and now - self.interrupt_times[0] > INTERRUPT_WINDOW_SEC
        ):
            self.interrupt_times.popleft()
        if len(self.interrupt_times) > INTERRUPT_BURST_LIMIT:
            self.interrupted_broker = True


class SessionRegistry:
    """In-memory call registry enforcing a global concurrency cap."""

    # shortcut: single-process memory state; keep uvicorn at --workers 1.
    def __init__(self, max_concurrent: int = 3) -> None:
        self.max_concurrent = max_concurrent
        self._sessions: dict[str, CallSession] = {}
        self._by_caller: dict[str, CallSession] = {}
        self._lock = asyncio.Lock()

    @property
    def active_count(self) -> int:
        return len(self._sessions)

    async def register(self, session: CallSession) -> bool:
        async with self._lock:
            if session.call_sid in self._sessions:
                return True
            if len(self._sessions) >= self.max_concurrent:
                return False
            self._sessions[session.call_sid] = session
            self._by_caller[session.caller_id] = session
            return True

    def get(self, call_sid: str) -> CallSession | None:
        return self._sessions.get(call_sid)

    def get_by_caller(self, caller_id: str) -> CallSession | None:
        return self._by_caller.get(caller_id)

    async def remove(self, call_sid: str) -> None:
        async with self._lock:
            session = self._sessions.pop(call_sid, None)
            caller_id = getattr(session, "caller_id", None)
            if caller_id is not None and self._by_caller.get(caller_id) is session:
                self._by_caller.pop(caller_id, None)

    def all_sessions(self) -> list[CallSession]:
        return list(self._sessions.values())
