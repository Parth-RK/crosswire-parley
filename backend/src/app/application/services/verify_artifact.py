"""Artifact verification use case: fuzzy match + SQLite update + Dossier."""

from __future__ import annotations

from dataclasses import dataclass

from app.application.ports.chapters import ChapterCatalog, ChapterNotFoundError
from app.application.ports.repositories import SessionRepo
from app.application.services.story_resolver import StoryResolver
from app.domain.models.dossier import PsychologicalDossier
from app.domain.services.verifier import (
    DEFAULT_MATCH_THRESHOLD,
    build_dossier,
    verify_artifact,
)


class ArtifactNotReleasedError(LookupError):
    """Raised when the caller has no released artifact session."""


@dataclass(frozen=True, slots=True)
class VerifyArtifactOutcome:
    verified: bool
    similarity: float
    dossier: PsychologicalDossier | None


class VerifyArtifactService:
    """Verify the caller's heard artifact sentence and build the Dossier."""

    def __init__(
        self,
        *,
        session_repo: SessionRepo,
        chapters: ChapterCatalog,
        story_resolver: StoryResolver | None = None,
    ) -> None:
        self._session_repo = session_repo
        self._chapters = chapters
        self._story_resolver = story_resolver or StoryResolver()

    async def verify(
        self,
        *,
        caller_id: str,
        submitted_text: str,
        chapter_id: str | None = None,
    ) -> VerifyArtifactOutcome:
        session = await self._session_repo.get_latest_released_session(
            caller_id, chapter_id=chapter_id
        )
        if session is None:
            raise ArtifactNotReleasedError(
                "No released intel sentence for this caller"
            )

        threshold = DEFAULT_MATCH_THRESHOLD
        chapter = None
        try:
            chapter = self._chapters.get(session.chapter_id)
            threshold = chapter.artifact_match_threshold
        except ChapterNotFoundError:
            pass

        result = verify_artifact(
            submitted_text, session.session_intel_sentence, threshold=threshold
        )
        dossier: PsychologicalDossier | None = None
        if result.verified:
            raw_story_id = session.final_state.get("session_story_id")
            story_id = raw_story_id if isinstance(raw_story_id, str) else None
            story = (
                await self._story_resolver.resolve(
                    chapter, story_id=story_id, caller_id=caller_id
                )
                if chapter is not None
                else None
            )
            raw_lead_id = session.final_state.get("session_lead_id")
            lead_id = raw_lead_id if isinstance(raw_lead_id, str) else None
            lead = (
                chapter.resolve_lead(
                    session.session_intel_sentence, lead_id=lead_id, story=story
                )
                if chapter is not None
                else None
            )
            is_custom = story is not None and story.source == "custom"
            await self._session_repo.mark_intel_verified(
                session.call_sid,
                verdict_code=lead.verdict_code if lead is not None else None,
                award_bonus=not is_custom,
            )
            dossier = build_dossier(
                chapter_id=session.chapter_id,
                difficulty=session.difficulty,
                duration_sec=session.duration_sec,
                call_status=session.call_status,
                final_state=session.final_state,
                lead=lead,
                chapter=chapter,
                story=story,
            )
        return VerifyArtifactOutcome(
            verified=result.verified,
            similarity=result.similarity,
            dossier=dossier,
        )
