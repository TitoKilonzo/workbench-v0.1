from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import config, ratelimit
from app.db import session


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("WB_SECRET_KEY", "test-only-secret-key-0123456789abcdef")
    monkeypatch.setenv("WB_DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("WB_STORAGE_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("WB_COOKIE_SECURE", "false")
    config.get_settings.cache_clear()
    session.get_engine.cache_clear()
    ratelimit.reset()
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
