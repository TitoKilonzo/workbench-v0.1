import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.core import config, ratelimit
from app.db import session

# Set to e.g. postgresql://user:pass@127.0.0.1:5432/postgres to test on PostgreSQL.
POSTGRES = os.environ.get("WB_TEST_POSTGRES_URL")
MIGRATIONS = Path(__file__).parents[2] / "prisma" / "migrations"


@pytest.fixture
def database_url(tmp_path: Path) -> Iterator[str]:
    """SQLite by default; otherwise a fresh database built from the Prisma migrations."""
    if not POSTGRES:
        yield f"sqlite:///{tmp_path}/test.db"
        return
    name = f"wb_test_{uuid.uuid4().hex}"
    base = POSTGRES.rsplit("/", 1)[0]
    with psycopg.connect(POSTGRES, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"'.encode())
    with psycopg.connect(f"{base}/{name}", autocommit=True) as database:
        for script in sorted(MIGRATIONS.glob("*/migration.sql")):
            database.execute(script.read_bytes())
    yield f"{base}/{name}".replace("postgresql://", "postgresql+psycopg://")
    session.get_engine().dispose()
    with psycopg.connect(POSTGRES, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)'.encode())


@pytest.fixture
def client(tmp_path: Path, database_url: str,
           monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("WB_SECRET_KEY", "test-only-secret-key-0123456789abcdef")
    monkeypatch.setenv("WB_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("WB_DATABASE_URL", database_url)
    monkeypatch.setenv("WB_STORAGE_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("WB_COOKIE_SECURE", "false")
    monkeypatch.setenv("WB_ALLOW_LOCAL_CONNECTIONS", "true")
    monkeypatch.delenv("WB_REDIS_URL", raising=False)
    config.get_settings.cache_clear()
    session.get_engine.cache_clear()
    ratelimit.reset()
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
