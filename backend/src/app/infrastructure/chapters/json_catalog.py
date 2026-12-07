"""Loads and validates declarative chapters/*.json at startup."""

from __future__ import annotations

from pathlib import Path

from app.application.ports.chapters import ChapterNotFoundError
from app.domain.models.chapter import ChapterProfile


def resolve_chapters_dir(configured: Path | None = None) -> Path:
    """Locate the chapters directory containing *.json definitions."""
    if configured is not None:
        return configured
    for local in (Path("chapters"), Path("../chapters")):
        if local.is_dir() and any(local.glob("*.json")):
            return local
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "chapters"
        if candidate.is_dir() and any(candidate.glob("*.json")):
            return candidate
    return Path("chapters")


class JsonChapterCatalog:
    """In-memory ChapterCatalog hydrated from JSON files in a directory."""

    def __init__(
        self,
        chapters_dir: Path | None = None,
        *,
        default_chapter_id: str = "the_broker",
    ) -> None:
        self._dir = resolve_chapters_dir(chapters_dir)
        self._default_id = default_chapter_id
        self._chapters: dict[str, ChapterProfile] = {}
        self.reload()

    def reload(self) -> None:
        loaded: dict[str, ChapterProfile] = {}
        if not self._dir.is_dir():
            raise FileNotFoundError(
                f"Chapters directory not found: {self._dir}"
            )
        for path in sorted(self._dir.glob("*.json")):
            profile = ChapterProfile.model_validate_json(
                path.read_text(encoding="utf-8")
            )
            if profile.chapter_id in loaded:
                raise ValueError(
                    f"Duplicate chapter_id {profile.chapter_id!r} in {path}"
                )
            loaded[profile.chapter_id] = profile
        if not loaded:
            raise ValueError(f"No chapter JSON files found in {self._dir}")
        self._chapters = loaded

    def get(self, chapter_id: str) -> ChapterProfile:
        chapter = self._chapters.get(chapter_id)
        if chapter is None:
            raise ChapterNotFoundError(f"Unknown chapter: {chapter_id!r}")
        return chapter

    def list_all(self) -> list[ChapterProfile]:
        return list(self._chapters.values())

    def default_chapter(self) -> ChapterProfile:
        if self._default_id in self._chapters:
            return self._chapters[self._default_id]
        return next(iter(self._chapters.values()))
