"""Declarative ChapterProfile contract loaded from /chapters/*.json."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.models.state import Difficulty, TacticID


class StoryAngle(BaseModel):
    """One non-prescriptive playable cover/approach shown in the pre-call brief."""

    label: str = Field(min_length=1, max_length=32)
    hint: str = Field(min_length=1, max_length=140)


class StoryBrief(BaseModel):
    """Chapter-level shared mystery — public fields are safe for GET /api/chapters."""

    case_code: str = Field(default="", max_length=48)
    hook: str = Field(default="", max_length=240)
    player_role: str = Field(default="", max_length=160)
    situation: str = Field(default="", max_length=240)
    objective: str = Field(default="", max_length=180)
    rival_threat: str = Field(default="", max_length=180)
    cover_angles: list[StoryAngle] = Field(default_factory=list, max_length=4)
    # SERVER-ONLY — never serialized in GET /api/chapters, POST /api/custom-story, or UIEvent:
    npc_context: str = Field(default="", max_length=400)
    domain_scope: str = Field(default="", max_length=260)


class IntelLead(BaseModel):
    """One secret spoken artifact paired with its post-decrypt narrative payoff."""

    lead_id: str = Field(pattern=r"^[a-z0-9_]+$")
    sentence: str = Field(min_length=1, max_length=240)
    verdict_code: str = Field(default="INTEL VERIFIED", max_length=64)
    epilogue: str = Field(default="", max_length=420)
    consequence_stamp: str = Field(default="", max_length=80)
    next_hook: str = Field(default="", max_length=180)


class TierStoryOverlay(BaseModel):
    """Per-tier narrative stakes and greeting owned by a StoryPack."""

    tier_label: str = Field(default="", max_length=64)
    tier_stakes: str = Field(default="", max_length=220)
    opening_line: str = Field(default="", max_length=280)


class StoryEconomics(BaseModel):
    """Grounded VOI pricing parameters for a StoryPack (server-side source of truth)."""

    model_config = ConfigDict(extra="ignore")

    currency: str = Field(default="USD", max_length=8)
    exposure_usd: int = Field(gt=0, le=100_000_000)
    lead_scope_share: float = Field(default=0.35, ge=0.05, le=1.0)
    p_actionable: float = Field(default=0.55, ge=0.10, le=1.0)
    net_recovery_factor: float = Field(default=0.85, ge=0.20, le=1.0)
    broker_fee_rate: float = Field(default=0.16, ge=0.05, le=0.35)
    basis_note: str = Field(default="", max_length=160)


class StoryPack(BaseModel):
    """Unified runtime plot contract shared by preset stories and custom generated plots."""

    story_id: str = Field(pattern=r"^[a-z0-9_]+$", max_length=64)
    source: Literal["preset", "custom"] = "preset"
    title: str = Field(min_length=1, max_length=64)
    brief: StoryBrief
    economics: StoryEconomics | None = None
    tier_overlays: dict[Difficulty, TierStoryOverlay] = Field(default_factory=dict)
    loss_fallout: dict[str, str] = Field(default_factory=dict)
    returning_hooks: dict[str, str] = Field(default_factory=dict)
    callback_hooks: dict[str, str] = Field(default_factory=dict)
    leads: list[IntelLead] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_leads(self) -> StoryPack:
        seen_ids: set[str] = set()
        sentences: list[str] = []
        for lead in self.leads:
            if lead.lead_id in seen_ids:
                raise ValueError(f"duplicate lead_id: {lead.lead_id}")
            seen_ids.add(lead.lead_id)
            sentence = lead.sentence.strip()
            if not sentence:
                raise ValueError(f"lead {lead.lead_id} has empty sentence")
            sentences.append(sentence)
        if self.source == "preset" and len(sentences) < 20:
            raise ValueError(
                f"preset story {self.story_id!r} must define at least 20 leads"
            )
        if len(set(sentences)) != len(sentences):
            raise ValueError(
                f"story {self.story_id!r} lead sentences must be unique"
            )
        return self

    def overlay_for(self, difficulty: Difficulty) -> TierStoryOverlay:
        return self.tier_overlays.get(difficulty, TierStoryOverlay())

    def resolve_lead(
        self, sentence: str, lead_id: str | None = None
    ) -> IntelLead | None:
        if lead_id:
            for lead in self.leads:
                if lead.lead_id == lead_id:
                    return lead
        target = sentence.strip()
        for lead in self.leads:
            if lead.sentence.strip() == target:
                return lead
        return None


class DifficultyConfig(BaseModel):
    """Per-tier configuration for a chapter."""

    label: str
    tagline: str
    tier_label: str = ""
    tier_stakes: str = ""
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
    loss_fallout: dict[str, str] = Field(default_factory=dict)
    returning_hooks: dict[str, str]
    callback_hooks: dict[str, str] = Field(default_factory=dict)
    name_ask_hint: str = ""
    repeat_intel_refusal_hint: str = ""
    deal_refusal_hints: dict[str, str] = Field(default_factory=dict)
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
    allows_custom_story: bool = True
    default_story_id: str = ""
    custom_story_examples: list[str] = Field(default_factory=list, max_length=6)
    stories: list[StoryPack] = Field(default_factory=list)
    # Legacy v1.0-v1.2 inline story fields kept optional for backwards compatibility:
    story: StoryBrief | None = None
    persona: PersonaConfig
    difficulties: dict[Difficulty, DifficultyConfig]
    tactics: dict[TacticID, TacticPattern]
    leads: list[IntelLead] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)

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

    @model_validator(mode="after")
    def _normalize_stories_and_artifacts(self) -> ChapterProfile:
        if self.stories:
            seen_story_ids: set[str] = set()
            for pack in self.stories:
                if pack.story_id in seen_story_ids:
                    raise ValueError(f"duplicate story_id: {pack.story_id}")
                seen_story_ids.add(pack.story_id)
            if not self.default_story_id or self.default_story_id not in seen_story_ids:
                self.default_story_id = self.stories[0].story_id
            default_pack = self.default_story()
            if default_pack is not None:
                self.story = self.story or default_pack.brief
                self.leads = self.leads or list(default_pack.leads)
                self.artifacts = [lead.sentence.strip() for lead in default_pack.leads]
            return self

        if self.leads:
            seen_ids: set[str] = set()
            sentences: list[str] = []
            for lead in self.leads:
                if lead.lead_id in seen_ids:
                    raise ValueError(f"duplicate lead_id: {lead.lead_id}")
                seen_ids.add(lead.lead_id)
                sentence = lead.sentence.strip()
                if not sentence:
                    raise ValueError(f"lead {lead.lead_id} has empty sentence")
                sentences.append(sentence)
            if len(sentences) < 20:
                raise ValueError("chapter must define at least 20 non-empty leads")
            if len(set(sentences)) != len(sentences):
                raise ValueError("chapter lead sentences must be unique")
            self.artifacts = sentences
            if self.story is not None:
                overlays = {
                    tier: TierStoryOverlay(
                        tier_label=cfg.tier_label,
                        tier_stakes=cfg.tier_stakes,
                        opening_line=cfg.opening_line,
                    )
                    for tier, cfg in self.difficulties.items()
                }
                self.default_story_id = self.default_story_id or self.chapter_id
                self.stories = [
                    StoryPack(
                        story_id=self.default_story_id,
                        source="preset",
                        title=self.subtitle or self.title,
                        brief=self.story,
                        tier_overlays=overlays,
                        loss_fallout=dict(self.persona.loss_fallout),
                        returning_hooks=dict(self.persona.returning_hooks),
                        leads=list(self.leads),
                    )
                ]
            return self

        cleaned = [str(item).strip() for item in self.artifacts if str(item).strip()]
        if len(cleaned) < 20:
            raise ValueError("chapter must define at least 20 non-empty artifacts")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("chapter artifacts must be unique")
        self.artifacts = cleaned
        return self

    def default_story(self) -> StoryPack | None:
        if not self.stories:
            return None
        for pack in self.stories:
            if pack.story_id == self.default_story_id:
                return pack
        return self.stories[0]

    def get_preset_story(self, story_id: str | None) -> StoryPack | None:
        if not self.stories:
            return None
        if not story_id:
            return self.default_story()
        for pack in self.stories:
            if pack.story_id == story_id:
                return pack
        return None

    def resolve_lead(
        self,
        sentence: str,
        lead_id: str | None = None,
        story: StoryPack | None = None,
    ) -> IntelLead | None:
        if story is not None:
            found = story.resolve_lead(sentence, lead_id=lead_id)
            if found is not None:
                return found
        for pack in self.stories:
            found = pack.resolve_lead(sentence, lead_id=lead_id)
            if found is not None:
                return found
        if not self.leads:
            return None
        if lead_id:
            for lead in self.leads:
                if lead.lead_id == lead_id:
                    return lead
        target = sentence.strip()
        for lead in self.leads:
            if lead.sentence.strip() == target:
                return lead
        return None

    def memory_scope_key(self, story: StoryPack | None = None) -> str:
        """Scope caller memory per preset story; custom plots stay isolated."""
        if story is None:
            return self.chapter_id
        if story.source == "custom":
            return f"{self.chapter_id}:custom"
        if story.story_id == self.default_story_id:
            return self.chapter_id
        return f"{self.chapter_id}:{story.story_id}"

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

    def loss_fallout_line(
        self, status_value: str, story: StoryPack | None = None
    ) -> str | None:
        if story is not None and status_value in story.loss_fallout:
            return story.loss_fallout[status_value]
        return self.persona.loss_fallout.get(status_value)

    def returning_hook(
        self,
        last_outcome: str | None,
        last_lie: str | None = None,
        story: StoryPack | None = None,
        *,
        known_name: str | None = None,
        recency: str = "none",
        intel_verified: bool = False,
        last_verdict_code: str | None = None,
    ) -> str | None:
        if not last_outcome or last_outcome == "NONE":
            return None
        key = "LOST_SUSPICION" if last_outcome == "HUNG_UP" else last_outcome
        spoken_lie = last_lie.replace("_", " ").strip() if last_lie else ""
        verdict_short = (
            last_verdict_code.split("//")[-1].strip().title()
            if last_verdict_code
            else "that last lead"
        )
        name_clean = known_name.strip() if known_name else ""
        fmt = {
            "last_lie": spoken_lie or "that story",
            "known_name": name_clean or "caller",
            "known_name_prefix": f"{name_clean}. " if name_clean else "",
            "verdict_short": verdict_short,
            "last_verdict_code": last_verdict_code or "that lead",
        }

        if recency in ("immediate", "recent"):
            cb_key = (
                "WON_VERIFIED_IMMEDIATE"
                if key == "WON" and intel_verified
                else (
                    "WON_UNVERIFIED_IMMEDIATE"
                    if key == "WON"
                    else f"{key}_IMMEDIATE"
                )
            )
            cb_template = (
                story.callback_hooks.get(cb_key)
                if story is not None and story.callback_hooks
                else None
            ) or self.persona.callback_hooks.get(cb_key)
            if cb_template:
                return cb_template.format(**fmt)

        template = (
            story.returning_hooks.get(key)
            if story is not None and story.returning_hooks
            else None
        ) or self.persona.returning_hooks.get(key)
        if not template:
            return None
        rendered = template.format(**fmt)
        return f"{name_clean}. {rendered}" if name_clean and "{known_name" not in template else rendered

    def resolve_opening_line(
        self,
        difficulty: Difficulty,
        last_outcome: str | None = None,
        exposed_weaknesses: list[str] | None = None,
        story: StoryPack | None = None,
        *,
        known_name: str | None = None,
        recency: str = "none",
        intel_verified: bool = False,
        last_verdict_code: str | None = None,
    ) -> str:
        """Choose returning-caller taunt, callback hook, or story/tier opening line."""
        active_story = story
        if active_story is None:
            active_story = self.default_story()
        # Custom one-shots skip returning hooks so prior calls never bleed into a fresh plot.
        if active_story is None or active_story.source != "custom":
            last_lie = exposed_weaknesses[-1] if exposed_weaknesses else None
            hook = self.returning_hook(
                last_outcome,
                last_lie,
                story=active_story,
                known_name=known_name,
                recency=recency,
                intel_verified=intel_verified,
                last_verdict_code=last_verdict_code,
            )
            if hook:
                return hook
        if active_story is not None:
            overlay_opening = active_story.overlay_for(difficulty).opening_line.strip()
            if overlay_opening:
                return overlay_opening
        return self.difficulty_config(difficulty).opening_line
