"""Structured JSON per-turn TTFB & eval duration telemetry logger."""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("app.telemetry.latency")


class LatencyTelemetry:
    """Emit structured per-turn latency events and warn above threshold."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        target_ttfb_ms: int = 800,
        warn_ttfb_ms: int = 1200,
    ) -> None:
        self.enabled = enabled
        self.target_ttfb_ms = target_ttfb_ms
        self.warn_ttfb_ms = warn_ttfb_ms

    def record(self, metrics: dict[str, Any]) -> None:
        if not self.enabled:
            return
        ttfb = metrics.get("first_ws_text_ms")
        payload = {
            "event": "turn_latency",
            "target_ttfb_ms": self.target_ttfb_ms,
            **metrics,
        }
        serialized = json.dumps(payload, sort_keys=True)
        if isinstance(ttfb, int) and ttfb > self.warn_ttfb_ms:
            logger.warning(serialized)
        else:
            logger.info(serialized)
