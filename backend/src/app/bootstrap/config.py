"""Typed environment contract loaded from .env / environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.models.state import Difficulty


class Settings(BaseSettings):
    """Application settings loaded from environment / .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Server & Chapters ---
    public_host: str = "localhost:8000"
    sqlite_path: Path = Path("./data/broker.db")
    chapters_dir: Path | None = None
    default_chapter_id: str = "the_broker"
    environment: Literal["development", "production"] = "development"

    # --- LiteLLM dual-path models ---
    fast_model: str = "gemini/gemini-2.5-flash"
    eval_model: str = "gemini/gemini-2.5-flash"
    fast_max_tokens: int = Field(default=100, gt=0)
    eval_max_tokens: int = Field(default=350, gt=0)
    eval_wait_ms: int = Field(default=550, ge=0)
    disable_thinking: bool = True
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # --- Twilio core & Voice JS SDK ---
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: str = ""
    twilio_twiml_app_sid: str = ""
    twilio_phone_number: str = ""
    ui_token_secret: str = ""

    # --- ElevenLabs v4 voice IDs (VOICE_ID-v4-SPEED_STABILITY_SIMILARITY); blank uses Twilio default ---
    voice_id_easy: str = ""
    voice_id_medium: str = ""
    voice_id_hard: str = ""
    voice_id_hell: str = ""

    # --- FinOps guardrails ---
    max_daily_seconds_per_caller: int = Field(default=600, gt=0)
    usage_alert_usd: float = Field(default=10.00, ge=0)
    usage_kill_switch_usd: float = Field(default=18.00, ge=0)

    # --- QA telemetry & latency ---
    telemetry_log_latency: bool = True
    latency_target_ttfb_ms: int = Field(default=800, gt=0)
    latency_warn_ttfb_ms: int = Field(default=1200, gt=0)

    # --- Idle silence guardrails ---
    idle_silence_warn_sec: int = Field(default=15, gt=0)
    idle_silence_hangup_sec: int = Field(default=30, gt=0)

    # --- Anti-fraud & rate limits ---
    max_concurrent_calls: int = Field(default=3, gt=0)
    token_rate_limit_per_hour: int = Field(default=10, gt=0)
    story_rate_limit_per_hour: int = Field(default=5, gt=0)
    pstn_max_duration_sec: int = Field(default=240, gt=0)

    @field_validator("public_host")
    @classmethod
    def _normalize_public_host(cls, value: str) -> str:
        host = value.strip().rstrip("/")
        for prefix in ("https://", "http://", "wss://", "ws://"):
            host = host.removeprefix(prefix)
        return host

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def enforce_signatures(self) -> bool:
        return self.is_production

    @property
    def base_url(self) -> str:
        return f"https://{self.public_host}"

    @property
    def relay_ws_url(self) -> str:
        return f"wss://{self.public_host}/ws/relay"

    @property
    def voice_ids(self) -> dict[str, str]:
        return {
            Difficulty.EASY.value: self.voice_id_easy,
            Difficulty.MEDIUM.value: self.voice_id_medium,
            Difficulty.HARD.value: self.voice_id_hard,
            Difficulty.HELL.value: self.voice_id_hell,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
