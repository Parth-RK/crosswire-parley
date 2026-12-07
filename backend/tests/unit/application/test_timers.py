"""T1-SILENCE-01 — IdleSilenceWatcher (warn / hangup) and AuctionTimer."""

from __future__ import annotations

import asyncio

from app.application.services.call_session import CallSession
from app.application.services.timers import AuctionTimer, IdleSilenceWatcher
from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import CallStatus, ClientType, Difficulty, TacticID
from app.domain.services.psych_engine import new_state


def _make_session(
    broker_profile: ChapterProfile, *, time_remaining: int = 180
) -> CallSession:
    state = new_state(
        call_sid="CA-TIMER",
        caller_id="browser-timer",
        chapter=broker_profile,
        difficulty=Difficulty.EASY,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    ).model_copy(update={"time_remaining_sec": time_remaining})
    return CallSession(
        session_id="VX-TIMER",
        chapter=broker_profile,
        state=state,
        client_type=ClientType.BROWSER_SDK,
    )


async def test_auction_timer_expires_and_calls_on_expire(
    broker_profile: ChapterProfile,
) -> None:
    session = _make_session(broker_profile, time_remaining=1)
    ticks = 0
    expired = False

    async def on_tick() -> None:
        nonlocal ticks
        ticks += 1

    async def on_expire() -> None:
        nonlocal expired
        expired = True

    timer = AuctionTimer(
        session, on_tick=on_tick, on_expire=on_expire, interval=0.01
    )
    await asyncio.wait_for(timer.run(), timeout=1.0)

    assert ticks == 1
    assert expired is True
    assert session.state.time_remaining_sec == 0
    assert session.state.call_status is CallStatus.LOST_SOLD_TO_RIVAL
    assert session.state.active_tactic is TacticID.TERMINATE_SOLD


async def test_idle_silence_watcher_warns_then_hangs_up(
    broker_profile: ChapterProfile,
) -> None:
    session = _make_session(broker_profile)
    # Simulate 15ms warn and 30ms hangup thresholds without waiting 30 real seconds.
    warned = False
    hung_up = False

    async def on_warn() -> None:
        nonlocal warned
        warned = True

    async def on_hangup() -> None:
        nonlocal hung_up
        hung_up = True

    watcher = IdleSilenceWatcher(
        session,
        on_warn=on_warn,
        on_hangup=on_hangup,
        warn_sec=0.02,  # type: ignore[arg-type]
        hangup_sec=0.05,  # type: ignore[arg-type]
        poll_interval=0.01,
    )
    await asyncio.wait_for(watcher.run(), timeout=1.0)

    assert warned is True
    assert hung_up is True
    assert session.idle_warned is True
