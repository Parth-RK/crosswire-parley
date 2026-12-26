"""Core psychological state vector, enums, and returning-caller context."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Difficulty(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    HELL = "HELL"


class CallStatus(str, Enum):
    ACTIVE = "ACTIVE"
    WON = "WON"
    LOST_SUSPICION = "LOST_SUSPICION"
    LOST_PATIENCE = "LOST_PATIENCE"
    LOST_SOLD_TO_RIVAL = "LOST_SOLD_TO_RIVAL"


class TacticID(str, Enum):
    ACCUSATION_AUDIT = "ACCUSATION_AUDIT"
    MIRRORING = "MIRRORING"
    LABELING = "LABELING"
    CALIBRATED_QUESTION = "CALIBRATED_QUESTION"
    FRAME_CONTROL = "FRAME_CONTROL"
    ARTIFICIAL_URGENCY = "ARTIFICIAL_URGENCY"
    EGO_BAITING = "EGO_BAITING"
    GUILT_INDUCTION = "GUILT_INDUCTION"
    SCARCITY = "SCARCITY"
    AUTHORITY = "AUTHORITY"
    COMMITMENT_TRAP = "COMMITMENT_TRAP"
    FINAL_TEST = "FINAL_TEST"
    RELEASE_INTEL = "RELEASE_INTEL"
    TERMINATE_HANGUP = "TERMINATE_HANGUP"
    TERMINATE_SOLD = "TERMINATE_SOLD"


TERMINAL_TACTICS = frozenset(
    {TacticID.RELEASE_INTEL, TacticID.TERMINATE_HANGUP, TacticID.TERMINATE_SOLD}
)


class ClientType(str, Enum):
    BROWSER_SDK = "browser_sdk"
    US_PSTN = "us_pstn"


class ReturningCallerContext(BaseModel):
    """Per-(caller_id, chapter_id) durable memory hydrated at call start."""

    caller_id: str
    chapter_id: str
    last_outcome: str = "NONE"
    last_difficulty: Difficulty = Difficulty.MEDIUM
    claimed_aliases: list[str] = Field(default_factory=list)
    exposed_weaknesses: list[str] = Field(default_factory=list)
    total_attempts: int = 0


class StateDelta(BaseModel):
    """Telemetry-friendly record of one turn's deterministic mutations."""

    compliance: float
    suspicion: float
    patience: float
    leverage_exposed: float


class UIEvent(BaseModel):
    """Compact state bus frame for ``/ws/ui/{caller_id}``."""

    event: Literal["STATE_UPDATE", "SESSION_ENDED"] = "STATE_UPDATE"
    chapter_id: str
    call_sid: str
    turn_count: int
    time_limit_sec: int = 0
    time_remaining_sec: int
    compliance: float
    suspicion: float
    patience: float
    leverage_exposed: float
    active_tactic: TacticID
    caller_lies_detected: int
    memory_flags: list[str]
    intel_released: bool
    call_status: CallStatus
    last_intent: str | None = None
    last_tone: str | None = None
    last_delta: StateDelta | None = None
    contradiction_detail: str | None = None
    evaluation_failed: bool = False


class StateVector(BaseModel):
    """Per-call deterministic psychological state."""

    model_config = ConfigDict(validate_assignment=True)

    call_sid: str
    caller_id: str
    chapter_id: str = "the_broker"
    difficulty: Difficulty
    turn_count: int = Field(default=0, ge=0)
    time_limit_sec: int = Field(gt=0)
    time_remaining_sec: int = Field(ge=0)
    compliance: float = Field(ge=0.0, le=1.0)
    suspicion: float = Field(ge=0.0, le=1.0)
    patience: float = Field(ge=0.0, le=1.0)
    leverage_exposed: float = Field(default=0.0, ge=0.0, le=1.0)
    active_tactic: TacticID
    tactic_history: list[TacticID] = Field(default_factory=list)
    memory_flags: list[str] = Field(default_factory=list)
    caller_lies_detected: int = Field(default=0, ge=0)
    last_contradiction_detail: str | None = None
    last_intent: str | None = None
    last_tone: str | None = None
    last_delta: StateDelta | None = None
    last_evaluation_failed: bool = False
    session_intel_sentence: str
    intel_released: bool = False
    call_status: CallStatus = CallStatus.ACTIVE

    @field_validator("memory_flags")
    @classmethod
    def _dedupe_memory_flags(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for flag in value:
            cleaned = str(flag).strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
        return result

    @property
    def is_terminal(self) -> bool:
        return self.call_status is not CallStatus.ACTIVE

    def to_ui_event(
        self, event: Literal["STATE_UPDATE", "SESSION_ENDED"] = "STATE_UPDATE"
    ) -> UIEvent:
        rounded_delta = (
            StateDelta(
                compliance=round(self.last_delta.compliance, 4),
                suspicion=round(self.last_delta.suspicion, 4),
                patience=round(self.last_delta.patience, 4),
                leverage_exposed=round(self.last_delta.leverage_exposed, 4),
            )
            if self.last_delta is not None
            else None
        )
        return UIEvent(
            event=event,
            chapter_id=self.chapter_id,
            call_sid=self.call_sid,
            turn_count=self.turn_count,
            time_limit_sec=self.time_limit_sec,
            time_remaining_sec=self.time_remaining_sec,
            compliance=round(self.compliance, 4),
            suspicion=round(self.suspicion, 4),
            patience=round(self.patience, 4),
            leverage_exposed=round(self.leverage_exposed, 4),
            active_tactic=self.active_tactic,
            caller_lies_detected=self.caller_lies_detected,
            memory_flags=list(self.memory_flags),
            intel_released=self.intel_released,
            call_status=self.call_status,
            last_intent=None if self.last_evaluation_failed else self.last_intent,
            last_tone=None if self.last_evaluation_failed else self.last_tone,
            last_delta=rounded_delta,
            contradiction_detail=self.last_contradiction_detail,
            evaluation_failed=self.last_evaluation_failed,
        )
