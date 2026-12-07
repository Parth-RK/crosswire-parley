"""Chapter catalog port protocol."""

from __future__ import annotations

from typing import Protocol

from app.domain.models.chapter import ChapterProfile


class ChapterNotFoundError(KeyError):
    """Raised when a requested chapter_id is not registered."""


class ChapterCatalog(Protocol):
    """Read-only catalog of validated chapter definitions."""

    def get(self, chapter_id: str) -> ChapterProfile: ...

    def list_all(self) -> list[ChapterProfile]: ...

    def default_chapter(self) -> ChapterProfile: ...
