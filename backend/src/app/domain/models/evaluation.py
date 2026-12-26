"""Slow-path evaluator contract models."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CallerIntent(str, Enum):
    STRONG_LEVERAGE = "STRONG_LEVERAGE"
    TACTICAL_EMPATHY = "TACTICAL_EMPATHY"
    CONCRETE_OFFER = "CONCRETE_OFFER"
    VAGUE_OR_STALL = "VAGUE_OR_STALL"
    BEG_OR_DISCOUNT = "BEG_OR_DISCOUNT"
    FLEX_STATUS = "FLEX_STATUS"
    HOSTILE_OR_INJECT = "HOSTILE_OR_INJECT"


class CallerTone(str, Enum):
    CALM = "CALM"
    CONFIDENT = "CONFIDENT"
    DEFENSIVE = "DEFENSIVE"
    DESPERATE = "DESPERATE"
    HOSTILE = "HOSTILE"


class EvaluatorOutput(BaseModel):
    """Structured JSON classification returned by the Slow Path evaluator."""

    model_config = ConfigDict(extra="ignore")

    caller_intent: CallerIntent
    caller_tone: CallerTone
    contradiction_detected: bool = False
    contradiction_detail: str | None = None
    new_memory_flags: list[str] = Field(default_factory=list)
    evaluation_failed: bool = False

    @field_validator("new_memory_flags")
    @classmethod
    def _clean_flags(cls, values: list[str]) -> list[str]:
        return [str(value).strip() for value in values if str(value).strip()]


def failed_evaluation() -> EvaluatorOutput:
    """Return a zero-penalty fallback marker when the Slow evaluator fails."""
    return EvaluatorOutput(
        caller_intent=CallerIntent.VAGUE_OR_STALL,
        caller_tone=CallerTone.CALM,
        contradiction_detected=False,
        contradiction_detail=None,
        new_memory_flags=[],
        evaluation_failed=True,
    )
