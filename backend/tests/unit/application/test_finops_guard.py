"""Cross-chapter 600s/day FinOps cap, kill-switch, and concurrent call cap."""

from __future__ import annotations

from tests.conftest import InMemoryFinOpsRepo, InMemoryFlagRepo

from app.application.services.call_session import CallSession, SessionRegistry
from app.application.services.finops_guard import FinOpsGuard
from app.domain.models.chapter import ChapterProfile
from app.domain.models.state import ClientType, Difficulty
from app.domain.services.psych_engine import new_state


def _make_guard(
    *,
    finops: InMemoryFinOpsRepo | None = None,
    flags: InMemoryFlagRepo | None = None,
    registry: SessionRegistry | None = None,
    max_daily: int = 600,
    max_concurrent: int = 3,
) -> FinOpsGuard:
    return FinOpsGuard(
        finops_repo=finops or InMemoryFinOpsRepo(),
        flag_repo=flags or InMemoryFlagRepo(),
        registry=registry or SessionRegistry(max_concurrent=max_concurrent),
        max_daily_seconds_per_caller=max_daily,
        max_concurrent_calls=max_concurrent,
    )


async def test_kill_switch_blocks_admission() -> None:
    flags = InMemoryFlagRepo()
    await flags.set_kill_switch(True)
    guard = _make_guard(flags=flags)

    result = await guard.can_accept_call("caller-1")
    assert result.allowed is False
    assert "kill switch" in result.reason


async def test_cross_chapter_daily_cap_blocks_at_600s() -> None:
    finops = InMemoryFinOpsRepo()
    await finops.add_daily_seconds("caller-1", 400)
    await finops.add_daily_seconds("caller-1", 200)
    guard = _make_guard(finops=finops, max_daily=600)

    result = await guard.can_accept_call("caller-1")
    assert result.allowed is False
    assert "daily cap" in result.reason


async def test_concurrent_cap_blocks_new_calls_but_allows_existing_sid(
    broker_profile: ChapterProfile,
) -> None:
    registry = SessionRegistry(max_concurrent=1)
    state = new_state(
        call_sid="CA-ACTIVE",
        caller_id="caller-1",
        chapter=broker_profile,
        difficulty=Difficulty.EASY,
        session_intel_sentence="The red ledger is buried under Pier Nine at midnight.",
    )
    await registry.register(
        CallSession(
            session_id="VX-1",
            chapter=broker_profile,
            state=state,
            client_type=ClientType.BROWSER_SDK,
        )
    )
    guard = _make_guard(registry=registry, max_concurrent=1)

    assert (await guard.can_accept_call("caller-2", "CA-NEW")).allowed is False
    assert (await guard.can_accept_call("caller-1", "CA-ACTIVE")).allowed is True
