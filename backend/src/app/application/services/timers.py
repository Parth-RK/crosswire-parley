"""Server-side AuctionTimer preemption and IdleSilenceWatcher."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from app.application.services.call_session import CallSession
from app.domain.models.state import CallStatus
from app.domain.services.psych_engine import tick


class AuctionTimer:
    """Server-side countdown that preempts the call when remaining hits zero."""

    def __init__(
        self,
        session: CallSession,
        *,
        on_tick: Callable[[], Awaitable[None]],
        on_expire: Callable[[], Awaitable[None]],
        interval: float = 1.0,
    ) -> None:
        self.session = session
        self.on_tick = on_tick
        self.on_expire = on_expire
        self.interval = interval

    async def run(self) -> None:
        step = max(1, int(self.interval))
        while self.session.is_active and self.session.state.time_remaining_sec > 0:
            await asyncio.sleep(self.interval)
            if self.session.closing:
                return
            async with self.session.state_lock:
                self.session.state = tick(self.session.state, step)
                status = self.session.state.call_status
            await self.on_tick()
            if status is not CallStatus.ACTIVE:
                await self.on_expire()
                return


class IdleSilenceWatcher:
    """Warn at ``warn_sec`` of dead air, terminate at ``hangup_sec``."""

    def __init__(
        self,
        session: CallSession,
        *,
        on_warn: Callable[[], Awaitable[None]],
        on_hangup: Callable[[], Awaitable[None]],
        warn_sec: int,
        hangup_sec: int,
        poll_interval: float = 1.0,
    ) -> None:
        self.session = session
        self.on_warn = on_warn
        self.on_hangup = on_hangup
        self.warn_sec = warn_sec
        self.hangup_sec = hangup_sec
        self.poll_interval = poll_interval

    async def run(self) -> None:
        while self.session.is_active:
            await asyncio.sleep(self.poll_interval)
            if self.session.closing:
                return
            idle = asyncio.get_running_loop().time() - self.session.last_activity
            if idle >= self.hangup_sec:
                await self.on_hangup()
                return
            if idle >= self.warn_sec and not self.session.idle_warned:
                self.session.idle_warned = True
                await self.on_warn()
