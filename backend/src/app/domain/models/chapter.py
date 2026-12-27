"""Declarative ChapterProfile contract loaded from /chapters/*.json."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from app.domain.models.state import Difficulty, TacticID


class DifficultyConfig(BaseModel):
    """Per-tier configuration for a chapter."""

    label: str
    tagline: str
    time_limit_sec: int = Field(gt=0)
    win_threshold: float = Field(gt=0.0, le=1.0)
    compliance: float = Field(ge=0.0, le=1.0)
    suspicion: float = Field(ge=0.0, le=1.0)
    patience: float = Field(ge=0.0, le=1.0)
    compliance_multiplier: float = Field(gt=0.0)
    suspicion_multiplier: float = Field(gt=0.0)
    patience_decay: float = Field(ge=0.0, le=1.0)
    accent: str
    speech_style: str = ""
    opening_line: str
    voice_id: str | None = None


class TacticPattern(BaseModel):
    """Prompt instruction, craft guidance, fallback line, and UI metadata for a tactic."""

    name: str
    source: str
    summary: str
    objective: str = ""
    tone_shift: str = ""
    anti_pattern: str = ""
    prompt_instruction: str
    fallback_line: str


class DTMFReactions(BaseModel):
    digit: str
    star: str
    pound: str


class PersonaConfig(BaseModel):
    system_premise: str
    language_rule: str
    release_prefix: str
    release_suffix: str
    idle_warning_line: str
    blocked_twiml_line: str
    dtmf_reactions: DTMFReactions
    terminal_lines: dict[str, str]
    returning_hooks: dict[str, str]
    voice_traits: list[str] = Field(default_factory=list)
    banned_phrases: list[str] = Field(default_factory=list)
    social_rules: list[str] = Field(default_factory=list)


class ChapterProfile(BaseModel):
    """Complete declarative definition of an interactive voice NPC chapter."""

    chapter_id: str = Field(pattern=r"^[a-z0-9_]+$")
    title: str
    subtitle: str
    tagline: str
    version: str = "1.0"
    npc_codename: str
    default_difficulty: Difficulty = Difficulty.MEDIUM
    rival_label: str = "line two"
    artifact_label: str = "Decrypt Intel"
    artifact_match_threshold: float = Field(default=85.0, ge=50.0, le=100.0)
    stt_hints: str = ""
    briefing_steps: list[str] = Field(default_factory=list)
    persona: PersonaConfig
    difficulties: dict[Difficulty, DifficultyConfig]
    tactics: dict[TacticID, TacticPattern]
    artifacts: list[str] = Field(min_length=20)

    @field_validator("difficulties")
    @classmethod
    def _require_all_difficulties(
        cls, value: dict[Difficulty, DifficultyConfig]
    ) -> dict[Difficulty, DifficultyConfig]:
        missing = [tier.value for tier in Difficulty if tier not in value]
        if missing:
            raise ValueError(f"missing difficulty tiers: {', '.join(missing)}")
        return value

    @field_validator("tactics")
    @classmethod
    def _require_all_tactics(
        cls, value: dict[TacticID, TacticPattern]
    ) -> dict[TacticID, TacticPattern]:
        missing = [tactic.value for tactic in TacticID if tactic not in value]
        if missing:
            raise ValueError(f"missing tactics: {', '.join(missing)}")
        return value

    @field_validator("artifacts")
    @classmethod
    def _require_unique_artifacts(cls, values: list[str]) -> list[str]:
        cleaned = [str(item).strip() for item in values if str(item).strip()]
        if len(cleaned) < 20:
            raise ValueError("chapter must define at least 20 non-empty artifacts")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("chapter artifacts must be unique")
        return cleaned

    def difficulty_config(self, difficulty: Difficulty) -> DifficultyConfig:
        return self.difficulties[difficulty]

    def spoken_intel(self, sentence: str) -> str:
        return sentence.strip().rstrip(".!?")

    def format_release_line(self, sentence: str) -> str:
        prefix = self.persona.release_prefix.strip()
        suffix = self.persona.release_suffix.strip()
        core = self.spoken_intel(sentence)
        return f"{prefix} {core}. {suffix}".strip()

    def terminal_line(self, status_value: str, sentence: str) -> str:
        if status_value == "WON":
            return self.format_release_line(sentence)
        return self.persona.terminal_lines.get(
            status_value, "This line is burned. Don't call back."
        )

    def returning_hook(
        self, last_outcome: str | None, last_lie: str | None = None
    ) -> str | None:
        if not last_outcome or last_outcome == "NONE":
            return None
        key = "LOST_SUSPICION" if last_outcome == "HUNG_UP" else last_outcome
        template = self.persona.returning_hooks.get(key)
        if not template:
            return None
        spoken_lie = last_lie.replace("_", " ").strip() if last_lie else ""
        return template.format(last_lie=spoken_lie or "that story")

    def resolve_opening_line(
        self,
        difficulty: Difficulty,
        last_outcome: str | None = None,
        exposed_weaknesses: list[str] | None = None,
    ) -> str:
        """Choose returning-caller taunt or tier opening line."""
        last_lie = exposed_weaknesses[-1] if exposed_weaknesses else None
        return (
            self.returning_hook(last_outcome, last_lie)
            or self.difficulty_config(difficulty).opening_line
        )
