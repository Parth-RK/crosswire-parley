"""GET /api/chapters — list declarative chapter metadata for the UI."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.application.ports.chapters import ChapterCatalog
from app.application.services.story_resolver import serialize_public_story
from app.domain.models.chapter import ChapterProfile
from app.interfaces.http.dependencies import get_chapters

router = APIRouter(tags=["chapters"])


def _serialize_chapter(chapter: ChapterProfile) -> dict[str, Any]:
    default_story = chapter.default_story()
    public_stories = [serialize_public_story(pack) for pack in chapter.stories]
    public_default = (
        serialize_public_story(default_story) if default_story is not None else None
    )
    return {
        "chapter_id": chapter.chapter_id,
        "title": chapter.title,
        "subtitle": chapter.subtitle,
        "tagline": chapter.tagline,
        "version": chapter.version,
        "npc_codename": chapter.npc_codename,
        "default_difficulty": chapter.default_difficulty.value,
        "rival_label": chapter.rival_label,
        "artifact_label": chapter.artifact_label,
        "artifact_match_threshold": chapter.artifact_match_threshold,
        "briefing_steps": chapter.briefing_steps,
        "allows_custom_story": chapter.allows_custom_story,
        "default_story_id": chapter.default_story_id,
        "custom_story_examples": chapter.custom_story_examples,
        "stories": public_stories,
        # Default story brief mirrored for legacy consumers:
        "story": public_default["brief"] if public_default is not None else None,
        "difficulties": {
            tier.value: {
                "label": cfg.label,
                "tagline": cfg.tagline,
                "tier_label": (
                    (default_story.overlay_for(tier).tier_label if default_story else "")
                    or cfg.tier_label
                ),
                "tier_stakes": (
                    (default_story.overlay_for(tier).tier_stakes if default_story else "")
                    or cfg.tier_stakes
                ),
                "time_limit_sec": cfg.time_limit_sec,
                "win_threshold": cfg.win_threshold,
                "compliance": cfg.compliance,
                "suspicion": cfg.suspicion,
                "patience": cfg.patience,
                "accent": cfg.accent,
            }
            for tier, cfg in chapter.difficulties.items()
        },
        "tactics": {
            tactic.value: {
                "name": pattern.name,
                "source": pattern.source,
                "summary": pattern.summary,
            }
            for tactic, pattern in chapter.tactics.items()
        },
    }


@router.get("/api/chapters")
async def list_chapters(
    chapters: Annotated[ChapterCatalog, Depends(get_chapters)],
) -> dict[str, Any]:
    default_id = chapters.default_chapter().chapter_id
    return {
        "default_chapter_id": default_id,
        "chapters": [_serialize_chapter(item) for item in chapters.list_all()],
    }
