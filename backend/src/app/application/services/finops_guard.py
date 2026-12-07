"""FinOps admission guardrails: kill-switch, concurrency cap, daily UTC cap."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.ports.repositories import FinOpsRepo, FlagRepo
from app.application.services.call_session import SessionRegistry


@dataclass(frozen=True, slots=True)
class AdmissionResult:
    allowed: bool
    reason: str = "ok"


class FinOpsGuard:
    """Enforce kill-switch, cross-chapter daily caller seconds cap, and call cap."""

    def __init__(
        self,
        *,
        finops_repo: FinOpsRepo,
        flag_repo: FlagRepo,
        registry: SessionRegistry,
        max_daily_seconds_per_caller: int,
        max_concurrent_calls: int,
    ) -> None:
        self._finops_repo = finops_repo
        self._flag_repo = flag_repo
        self._registry = registry
        self._max_daily_seconds = max_daily_seconds_per_caller
        self._max_concurrent = max_concurrent_calls

    async def can_accept_call(
        self, caller_id: str, call_sid: str = ""
    ) -> AdmissionResult:
        if await self._flag_repo.is_kill_switch_active():
            return AdmissionResult(False, "kill switch active")

        daily_used = await self._finops_repo.get_daily_seconds_used(caller_id)
        if daily_used >= self._max_daily_seconds:
            return AdmissionResult(False, f"daily cap reached ({daily_used}s)")

        already_active = bool(call_sid) and self._registry.get(call_sid) is not None
        if not already_active and self._registry.active_count >= self._max_concurrent:
            return AdmissionResult(
                False, f"concurrency cap reached ({self._registry.active_count})"
            )

        return AdmissionResult(True, "ok")
