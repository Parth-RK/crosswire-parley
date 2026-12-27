"""LiteLLM dual-path gateway: Fast streaming reply + Slow JSON evaluator."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.domain.models.evaluation import EvaluatorOutput, failed_evaluation

logger = logging.getLogger(__name__)


class EvaluatorParseError(ValueError):
    """Raised when the Slow-path model does not return a valid JSON object."""


def extract_json_object(content: str) -> dict[str, Any]:
    """Parse a JSON object from plain, fenced, or chatty model output."""
    if not content or not content.strip():
        raise EvaluatorParseError("empty evaluator response")

    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise EvaluatorParseError("no JSON object found in evaluator response")
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise EvaluatorParseError("malformed JSON in evaluator response") from exc

    if not isinstance(parsed, dict):
        raise EvaluatorParseError("evaluator response must be a JSON object")
    return parsed


def parse_evaluator_output(content: str) -> EvaluatorOutput:
    """Validate model JSON against the locked evaluator schema."""
    try:
        payload = extract_json_object(content)
        payload.pop("evaluation_failed", None)
        return EvaluatorOutput.model_validate(payload)
    except EvaluatorParseError:
        raise
    except Exception as exc:
        raise EvaluatorParseError(f"invalid evaluator payload: {exc}") from exc


def _chunk_text(chunk: Any) -> str:
    """Extract streaming text defensively across LiteLLM provider shapes."""
    try:
        choice = chunk.choices[0]
        delta = getattr(choice, "delta", None)
        if delta is not None:
            return getattr(delta, "content", None) or ""
        message = getattr(choice, "message", None)
        if message is not None:
            return getattr(message, "content", None) or ""
    except (AttributeError, IndexError, TypeError):
        return ""
    return ""


def _thinking_kwargs(model: str, disable_thinking: bool) -> dict[str, Any]:
    """Return provider-compatible kwargs to disable hidden reasoning tokens."""
    if not disable_thinking:
        return {}
    if model.startswith(("gemini/", "openai/", "vertex_ai/")):
        return {"reasoning_effort": "none"}
    return {}


class LiteLLMGateway:
    """Async LiteLLM adapter implementing the LLMGateway protocol."""

    def __init__(
        self,
        *,
        fast_model: str,
        eval_model: str,
        fast_max_tokens: int = 100,
        eval_max_tokens: int = 350,
        disable_thinking: bool = True,
    ) -> None:
        self.fast_model = fast_model
        self.eval_model = eval_model
        self.fast_max_tokens = fast_max_tokens
        self.eval_max_tokens = eval_max_tokens
        self.disable_thinking = disable_thinking

    async def stream_reply(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Yield token deltas from the blocking voice-path model."""
        response = await litellm.acompletion(
            model=self.fast_model,
            messages=messages,
            stream=True,
            max_tokens=max_tokens if max_tokens is not None else self.fast_max_tokens,
            temperature=temperature,
            **_thinking_kwargs(self.fast_model, self.disable_thinking),
        )
        async for chunk in response:
            text = _chunk_text(chunk)
            if text:
                yield text

    async def evaluate_turn_raw(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> EvaluatorOutput:
        """Run the Slow-path JSON classifier at temperature 0 (raises on bad output)."""
        response = await litellm.acompletion(
            model=self.eval_model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=max_tokens if max_tokens is not None else self.eval_max_tokens,
            **_thinking_kwargs(self.eval_model, self.disable_thinking),
        )
        try:
            content = response.choices[0].message.content or ""
        except (AttributeError, IndexError, TypeError) as exc:
            raise EvaluatorParseError("evaluator response missing message content") from exc
        return parse_evaluator_output(content)

    async def evaluate_turn(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> EvaluatorOutput:
        """Evaluator entry point that degrades safely instead of breaking a call."""
        try:
            return await self.evaluate_turn_raw(messages, max_tokens=max_tokens)
        except Exception:
            logger.exception("Slow-path evaluator failed; using zero-penalty fallback")
            return failed_evaluation()

    async def generate_story(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 900,
    ) -> dict[str, Any]:
        """Generate one custom StoryPack JSON object before dialing."""
        response = await litellm.acompletion(
            model=self.eval_model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.7,
            max_tokens=max_tokens,
            **_thinking_kwargs(self.eval_model, self.disable_thinking),
        )
        try:
            content = response.choices[0].message.content or ""
        except (AttributeError, IndexError, TypeError) as exc:
            raise EvaluatorParseError("story generator response missing message content") from exc
        return extract_json_object(content)
