"""In-memory sliding-window rate limiter (used on GET /token)."""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowRateLimiter:
    """Allow at most ``limit`` hits per key inside ``window_sec``."""

    # shortcut: single-process memory state; keep uvicorn at --workers 1.
    def __init__(
        self,
        limit: int,
        window_sec: float = 3600.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        if window_sec <= 0:
            raise ValueError("window_sec must be positive")
        self.limit = limit
        self.window_sec = window_sec
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str) -> bool:
        """Record a hit for ``key`` and return whether it is within the limit."""
        async with self._lock:
            now = self._clock()
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self.window_sec:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        """Clear one key (or every key) for deterministic tests."""
        if key is None:
            self._hits.clear()
        else:
            self._hits.pop(key, None)
