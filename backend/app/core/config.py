"""Application settings, loaded from environment variables (see .env.example)."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEV_SECRET = "dev-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "VocaHire AI"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    secret_key: str = INSECURE_DEV_SECRET
    access_token_minutes: int = 60
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:5173"])

    # --- Data stores ---
    database_url: str = "postgresql+asyncpg://vocahire:vocahire@localhost:5432/vocahire"
    redis_url: str | None = None  # optional: shared rate limiting across instances

    # --- Uploads ---
    max_resume_mb: int = 5
    max_audio_seconds: int = 180

    # --- AI providers ---
    # "groq" = real models through Groq; "mock" = demo mode, no keys needed.
    ai_provider: Literal["groq", "mock"] = "groq"
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_llm_model: str = "openai/gpt-oss-120b"
    groq_llm_fast_model: str = "openai/gpt-oss-20b"
    groq_stt_model: str = "whisper-large-v3-turbo"
    # "groq" = Orpheus voices on Groq; "browser" = the browser's own speech synthesis (free)
    tts_provider: Literal["groq", "browser", "mock"] = "groq"
    groq_tts_model: str = "canopylabs/orpheus-v1-english"
    groq_tts_voice: str = "troy"
    llm_timeout_seconds: float = 45.0

    # --- Interview limits ---
    max_questions_per_interview: int = 25
    max_probes_per_topic: int = 3

    # --- Retention ---
    default_retention_days: int = 365

    # --- Rate limits (requests per minute) ---
    rate_limit_auth_per_minute: int = 10
    rate_limit_upload_per_minute: int = 5
    rate_limit_default_per_minute: int = 120

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip().startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _check_production(self) -> Settings:
        if self.app_env == "production" and self.secret_key == INSECURE_DEV_SECRET:
            raise ValueError("SECRET_KEY must be set in production")
        return self

    @property
    def demo_mode(self) -> bool:
        """Demo mode runs mock AI providers; every simulated output is labelled."""
        return self.ai_provider == "mock" or not self.groq_api_key

    @property
    def effective_tts(self) -> str:
        if self.tts_provider == "groq" and self.demo_mode:
            return "browser"
        return self.tts_provider


@lru_cache
def get_settings() -> Settings:
    return Settings()
