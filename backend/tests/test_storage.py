from pathlib import Path

import boto3
import polars as pl
import pytest
from moto import mock_aws
from polars.testing import assert_frame_equal

from app.core import config
from app.storage import store


@mock_aws  # type: ignore[untyped-decorator,unused-ignore]
def test_s3_round_trip_and_immutability(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WB_SECRET_KEY", "test-only-secret-key-0123456789abcdef")
    monkeypatch.setenv("WB_STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("WB_S3_BUCKET", "wb-test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    config.get_settings.cache_clear()
    boto3.client("s3").create_bucket(Bucket="wb-test")
    frame = pl.DataFrame({"a": [1, 2]})
    store.save(frame, "p/v.parquet")
    with pytest.raises(FileExistsError):
        store.save(frame, "p/v.parquet")
    (tmp_path / "p" / "v.parquet").unlink()  # force a download from S3
    assert_frame_equal(store.scan("p/v.parquet").collect(), frame)
    config.get_settings.cache_clear()
