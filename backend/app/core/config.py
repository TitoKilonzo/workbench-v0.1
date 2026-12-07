"""Settings, read from environment variables prefixed WB_."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WB_")

    secret_key: SecretStr  # no default: the app must not start without one
    database_url: str = "sqlite:///./workbench.db"
    storage_dir: Path = Path("./data")
    s3_bucket: str | None = None  # set to store versions in S3-compatible storage
    s3_endpoint: str | None = None
    redis_url: str | None = None  # unset: jobs run inline (development and tests)
    allow_registration: bool = True
    cookie_secure: bool = True
    token_hours: int = 12
    max_upload_mb: int = 200
    encryption_key: SecretStr | None = None  # Fernet key; required for connections
    blocked_db_hosts: str = "db,redis,api,web,proxy,worker,migrate"
    allow_local_connections: bool = False  # development and tests only
    max_import_rows: int = 2_000_000


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if len(settings.secret_key.get_secret_value()) < 32:
        raise RuntimeError("WB_SECRET_KEY must be at least 32 characters")
    return settings
