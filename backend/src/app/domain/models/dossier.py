"""Post-call artifact verification and psychological dossier models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class VerificationResult(BaseModel):
    verified: bool
    similarity: float
    normalized_submitted: str
    normalized_expected: str


class PsychologicalDossier(BaseModel):
    chapter_id: str = "the_broker"
    difficulty: str
    duration_sec: int
    tactics_survived: list[str] = Field(default_factory=list)
    top_vulnerability: str
    next_tier: str
    call_status: str
    case_code: str = ""
    verdict_code: str = ""
    consequence_stamp: str = ""
    epilogue: str = ""
    next_hook: str = ""
    settled_price_usd: int | None = None
    deal_efficiency_pct: float | None = None
    deal_grade: str | None = None
