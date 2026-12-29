from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracao via variaveis de ambiente (.env)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    # Auth
    api_keys: str = Field(default="finpulse_demo_key_readonly,finpulse_demo_key_admin")
    api_key_cache_ttl_seconds: float = Field(default=60.0, ge=1.0)

    # Rate Limiting (Token Bucket)
    rate_limit_capacity: int = Field(default=60, ge=1)
    rate_limit_refill_per_second: float = Field(default=2.0, gt=0.0)

    # Database
    database_backend: Literal["memory", "postgres"] = Field(default="memory")
    database_url: str = Field(default="postgresql://finpulse:finpulse_dev@localhost:5432/finpulse")

    # RPA
    bcb_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    rpa_output_dir: Path = Field(default=Path("artifacts"))
    rpa_enable_playwright_capture: bool = Field(default=False)

    # Webhooks
    discord_webhook_url: str = Field(default="")
    slack_webhook_url: str = Field(default="")

    @property
    def valid_api_keys(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}
