"""LLM gateway port protocol."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from app.domain.models.evaluation import EvaluatorOutput


class LLMGateway(Protocol):
    """Dual-path LLM port implemented by infrastructure adapters."""

    def stream_reply(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Stream Fast-path reply tokens."""
        ...

    async def evaluate_turn(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> EvaluatorOutput:
        """Analyze caller move, tone, signals, conflicts, and typed memory updates."""
        ...
