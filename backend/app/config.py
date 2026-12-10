"""Application configuration, read from environment variables (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JENGA_", env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    static_dir: Path | None = None  # built frontend; served at / when present

    session_days: int = 30
    secure_cookies: bool = False  # set true when served over HTTPS
    login_max_attempts: int = 5
    login_window_seconds: int = 300

    max_upload_mb: int = 512
    download_timeout_seconds: int = 120
    download_retries: int = 3
    provider_min_interval_seconds: float = 1.5  # politeness delay between requests to lego.com
    provider_cache_hours: int = 24
    user_agent: str = "JengaLego/1.0 (self-hosted instruction library)"

    log_level: str = "INFO"
    initial_admin_username: str | None = None
    initial_admin_password: str | None = None

    @property
    def database_dir(self) -> Path:
        return self.data_dir / "database"

    @property
    def manuals_dir(self) -> Path:
        return self.data_dir / "manuals"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def database_path(self) -> Path:
        return self.database_dir / "jenga.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    def ensure_dirs(self) -> None:
        for d in (self.database_dir, self.manuals_dir, self.images_dir, self.backups_dir, self.logs_dir, self.tmp_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
