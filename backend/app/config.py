"""Application settings, loaded from environment variables and the repo-root .env."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"


class ConfigError(Exception):
    """Invalid configuration.

    Deliberately not a ValueError: pydantic would wrap a ValueError in a
    ValidationError whose text includes the input values. This one propagates
    as is, with a fixed message.
    """


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["fake", "anthropic"] = "fake"
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-haiku-5-5"
    debug_mode: bool = False
    cors_origins: str = "http://localhost:5173"
    scenarios_dir: Path = REPO_ROOT / "scenarios"
    log_dir: Path = REPO_ROOT / "data" / "logs"
    game_time_limit_seconds: int = Field(default=600, gt=0)
    wrong_accusation_penalty_seconds: int = Field(default=120, ge=0)
    max_wrong_accusations: int = Field(default=2, ge=1)
    # One LLM call runs inside the session lock; keep the worst case short:
    # timeout * (max_retries + 1).
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=1, ge=0)

    @model_validator(mode="after")
    def _require_api_key(self) -> Settings:
        """Checked whenever settings are loaded: server start-up and script start."""
        if self.llm_provider == "anthropic":
            key = self.anthropic_api_key
            if key is None or not key.get_secret_value().strip():
                raise ConfigError("LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY to be set")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
