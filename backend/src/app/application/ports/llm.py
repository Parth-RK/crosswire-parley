"""LLM gateway port protocol."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, Protocol

from app.domain.models.evaluation import EvaluatorOutput


class StoryGenerator(Protocol):
    """Port for generating structured custom StoryPack JSON on demand."""

    async def generate_story(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 900,
    ) -> dict[str, Any]:
        """Return a raw JSON object describing one custom StoryPack."""
        ...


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
