"""Slow-path evaluator contract models for adaptive negotiation perception."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MoveType(str, Enum):
    LEVERAGE_PLAY = "LEVERAGE_PLAY"
    EMPATHY_OR_RAPPORT = "EMPATHY_OR_RAPPORT"
    OFFER_OR_CONCESSION = "OFFER_OR_CONCESSION"
    CLARIFICATION = "CLARIFICATION"
    HEDGING_OR_STALL = "HEDGING_OR_STALL"
    BEG_OR_UNDERCUT = "BEG_OR_UNDERCUT"
    STATUS_FLEX = "STATUS_FLEX"
    PUSH_OR_TEST = "PUSH_OR_TEST"
    HOSTILE_OR_INJECT = "HOSTILE_OR_INJECT"


class CallerTone(str, Enum):
    CALM = "CALM"
    CONFIDENT = "CONFIDENT"
    DEFENSIVE = "DEFENSIVE"
    DESPERATE = "DESPERATE"
    HOSTILE = "HOSTILE"


class ConflictKind(str, Enum):
    NONE = "none"
    ASR_NOISE = "asr_noise"
    CLARIFICATION = "clarification"
    BARGAINING_SHIFT = "bargaining_shift"
    MINOR_HEDGE = "minor_hedge"
    SOFT_INCONSISTENCY = "soft_inconsistency"
    HARD_FACT_LIE = "hard_fact_lie"


class MemoryKind(str, Enum):
    FACT = "fact"
    TERM = "term"
    TELL = "tell"
    ASR_UNCLEAR = "unclear"


class CallerArchetype(str, Enum):
    UNKNOWN = "unknown"
    CREDIBLE_PRO = "credible_pro"
    NERVOUS_AMATEUR = "nervous_amateur"
    SMOOTH_BLUFF = "smooth_bluff"
    AGGRESSIVE_BULLY = "aggressive_bully"
    DESPERATE_BUYER = "desperate_buyer"
    ADVERSARIAL_INJECTOR = "adversarial_injector"


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    kind: MemoryKind
    key: str = Field(min_length=1, max_length=48)
    value: str = Field(min_length=1, max_length=80)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)

    @field_validator("key", "value")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        cleaned = str(value).strip()
        if not cleaned:
            raise ValueError("memory update key/value must not be blank")
        return cleaned


class SituationalSignals(BaseModel):
    model_config = ConfigDict(extra="ignore")

    move_strength: float = Field(default=0.5, ge=0.0, le=1.0)
    credibility: float = Field(default=0.5, ge=0.0, le=1.0)
    evasion: float = Field(default=0.0, ge=0.0, le=1.0)
    hesitation: float = Field(default=0.0, ge=0.0, le=1.0)
    desperation: float = Field(default=0.0, ge=0.0, le=1.0)
    rapport: float = Field(default=0.0, ge=0.0, le=1.0)
    leverage_signal: float = Field(default=0.0, ge=0.0, le=1.0)
    injection_risk: float = Field(default=0.0, ge=0.0, le=1.0)
    asr_clarity: float = Field(default=1.0, ge=0.0, le=1.0)


class CallerIdentityClaim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, max_length=32)
    claim_kind: Literal["none", "self_name", "alias", "third_party"] = "none"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class OfferExtraction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    amount_raw: float | None = Field(default=None, ge=0.0)
    unit: Literal["none", "usd", "k", "m", "lakh", "crore", "eur", "gbp", "inr"] = "none"
    multiplier_phrase: Literal["none", "double", "triple", "match", "split"] = "none"
    payment_rail: Literal["none", "wire", "escrow", "crypto", "cash"] = "none"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    asr_ambiguous: bool = False


class EvaluatorOutput(BaseModel):
    """Structured JSON analysis returned by the Slow path evaluator."""

    model_config = ConfigDict(extra="ignore")

    primary_move: MoveType
    caller_tone: CallerTone
    conflict_kind: ConflictKind = ConflictKind.NONE
    conflict_severity: float = Field(default=0.0, ge=0.0, le=1.0)
    conflict_fact_key: str | None = Field(default=None, max_length=48)
    conflict_detail: str | None = Field(default=None, max_length=160)
    signals: SituationalSignals = Field(default_factory=SituationalSignals)
    memory_updates: list[MemoryUpdate] = Field(default_factory=list, max_length=5)
    private_read: str = Field(default="", max_length=160)
    probe_target: str = Field(default="", max_length=120)
    caller_identity_claim: CallerIdentityClaim = Field(default_factory=CallerIdentityClaim)
    offer_extraction: OfferExtraction = Field(default_factory=OfferExtraction)
    claimed_payment_sent: bool = False
    escrow_pin_spoken: str | None = Field(default=None, max_length=8)
    last_intel_request: bool = False
    follow_up_status: Literal["none", "worked", "failed", "deflected", "needs_more"] = "none"
    evaluation_failed: bool = False

    @field_validator("conflict_fact_key", "conflict_detail")
    @classmethod
    def _clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("private_read", "probe_target")
    @classmethod
    def _clean_note(cls, value: str) -> str:
        return str(value).strip()


def failed_evaluation() -> EvaluatorOutput:
    """Return a zero-penalty fallback marker when the Slow evaluator fails."""
    return EvaluatorOutput(
        primary_move=MoveType.HEDGING_OR_STALL,
        caller_tone=CallerTone.CALM,
        conflict_kind=ConflictKind.NONE,
        conflict_severity=0.0,
        signals=SituationalSignals(),
        memory_updates=[],
        evaluation_failed=True,
    )
