"""Story resolution and on-demand custom story generation services."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.application.ports.chapters import ChapterCatalog
from app.application.ports.llm import StoryGenerator
from app.application.ports.repositories import CustomStoryRepo
from app.application.prompts.story_gen_prompt import build_story_gen_messages
from app.domain.models.chapter import ChapterProfile, StoryPack
from app.domain.services.story_validator import (
    StoryValidationError,
    sanitize_prompt_seed,
    validate_generated_story,
)


def serialize_public_story(story: StoryPack) -> dict[str, Any]:
    """Allowlist public StoryPack fields — NEVER leak npc_context, domain_scope, leads, or epilogue."""
    brief = story.brief
    return {
        "story_id": story.story_id,
        "source": story.source,
        "title": story.title,
        "brief": {
            "case_code": brief.case_code,
            "hook": brief.hook,
            "player_role": brief.player_role,
            "situation": brief.situation,
            "objective": brief.objective,
            "rival_threat": brief.rival_threat,
            "cover_angles": [
                {"label": angle.label, "hint": angle.hint}
                for angle in brief.cover_angles
            ],
        },
        "tier_overlays": {
            tier.value: {
                "tier_label": overlay.tier_label,
                "tier_stakes": overlay.tier_stakes,
            }
            for tier, overlay in story.tier_overlays.items()
        },
    }


class StoryResolver:
    """Resolve preset or owner-scoped custom StoryPacks for a chapter."""

    def __init__(self, *, custom_story_repo: CustomStoryRepo | None = None) -> None:
        self._custom_story_repo = custom_story_repo

    async def resolve(
        self,
        chapter: ChapterProfile,
        story_id: str | None = None,
        caller_id: str | None = None,
    ) -> StoryPack | None:
        cleaned = (story_id or "").strip()
        if cleaned:
            preset = chapter.get_preset_story(cleaned)
            if preset is not None:
                return preset
            if (
                cleaned.startswith("dyn_")
                and caller_id
                and self._custom_story_repo is not None
            ):
                raw_json = await self._custom_story_repo.get_custom_story(
                    cleaned, caller_id
                )
                if raw_json:
                    try:
                        return StoryPack.model_validate_json(raw_json)
                    except ValueError:
                        return chapter.default_story()
        return chapter.default_story()


class StoryGenerationDisabledError(RuntimeError):
    """Raised when a chapter disables custom story generation."""


class GenerateStoryService:
    """Generate, validate, and persist a 24h caller-scoped custom StoryPack."""

    def __init__(
        self,
        *,
        chapters: ChapterCatalog,
        generator: StoryGenerator,
        custom_story_repo: CustomStoryRepo,
        ttl_hours: int = 24,
    ) -> None:
        self._chapters = chapters
        self._generator = generator
        self._custom_story_repo = custom_story_repo
        self._ttl_hours = ttl_hours

    async def generate(
        self,
        *,
        chapter_id: str,
        caller_id: str,
        prompt_seed: str,
    ) -> tuple[StoryPack, str]:
        chapter = self._chapters.get(chapter_id)
        if not chapter.allows_custom_story:
            raise StoryGenerationDisabledError(
                f"Chapter {chapter.chapter_id!r} does not allow custom stories."
            )
        seed = sanitize_prompt_seed(prompt_seed)
        messages = build_story_gen_messages(chapter, seed)
        raw_payload = await self._generator.generate_story(messages, max_tokens=950)
        story_id = f"dyn_{uuid4().hex[:12]}"
        pack = validate_generated_story(
            raw_payload,
            chapter=chapter,
            story_id=story_id,
            prompt_seed=seed,
        )
        expires_at = (
            datetime.now(UTC) + timedelta(hours=self._ttl_hours)
        ).isoformat()
        await self._custom_story_repo.save_custom_story(
            story_id=pack.story_id,
            caller_id=caller_id,
            chapter_id=chapter.chapter_id,
            story_json=pack.model_dump_json(),
            expires_at=expires_at,
        )
        return pack, expires_at


__all__ = [
    "GenerateStoryService",
    "StoryGenerationDisabledError",
    "StoryResolver",
    "StoryValidationError",
    "serialize_public_story",
]
