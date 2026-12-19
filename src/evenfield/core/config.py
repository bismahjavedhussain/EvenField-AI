"""Runtime settings for EvenField AI.

All settings can be overridden with environment variables prefixed ``EVENFIELD_``
(for example ``EVENFIELD_MAX_WORKERS=16``) or a ``.env`` file in the working directory.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    """Repository root when running from a source checkout, else the working directory."""
    candidate = Path(__file__).resolve().parents[3]
    if (candidate / "pyproject.toml").is_file():
        return candidate
    return Path.cwd()


PROJECT_ROOT: Path = _project_root()


class EvenFieldSettings(BaseSettings):
    """Process-wide configuration (paths, endpoints, concurrency)."""

    model_config = SettingsConfigDict(env_prefix="EVENFIELD_", env_file=".env", extra="ignore")

    cache_dir: Path = Field(default=PROJECT_ROOT / "data" / "cache")
    output_dir: Path = Field(default=PROJECT_ROOT / "outputs")

    stac_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    s2_collection: str = "sentinel-2-l2a"
    s1_rtc_collection: str = "sentinel-1-rtc"
    s1_grd_collection: str = "sentinel-1-grd"

    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    # Commercial use requires an Open-Meteo subscription; with a key, point the URLs at the
    # ``customer-`` hosts (e.g. https://customer-archive-api.open-meteo.com/v1/archive).
    open_meteo_api_key: SecretStr | None = None

    # Browser origins allowed to call the API (comma-separated), e.g. the command centre in live mode.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    max_workers: int = Field(default=8, ge=1, le=64)
    http_timeout_s: float = Field(default=60.0, gt=0)
    http_retries: int = Field(default=5, ge=0, le=20)

    def ensure_dirs(self) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> EvenFieldSettings:
    settings = EvenFieldSettings()
    settings.ensure_dirs()
    return settings
