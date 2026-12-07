"""Immutable Parquet objects, on local disk or S3-compatible storage."""

import shutil
from pathlib import Path
from typing import Any

import boto3
import polars as pl

from app.core.config import get_settings


def _s3() -> Any:
    return boto3.client("s3", endpoint_url=get_settings().s3_endpoint)


def _local(key: str) -> Path:
    return get_settings().storage_dir / key


def save(frame: pl.DataFrame, key: str) -> None:
    """Write a new object. Existing keys are never overwritten."""
    settings = get_settings()
    path = _local(key)
    if path.exists():
        raise FileExistsError(f"object already exists: {key}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    frame.write_parquet(partial, compression="zstd")
    shutil.move(partial, path)
    if settings.s3_bucket:
        _s3().upload_file(str(path), settings.s3_bucket, key)


def local_path(key: str) -> Path:
    """Local file for a key; downloads and caches it when S3 is the store."""
    settings = get_settings()
    path = _local(key)
    if not path.exists():
        if not settings.s3_bucket:
            raise FileNotFoundError(f"missing stored object: {key}")
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".download")
        _s3().download_file(settings.s3_bucket, key, str(partial))
        shutil.move(partial, path)
    return path


def scan(key: str) -> pl.LazyFrame:
    return pl.scan_parquet(local_path(key))


def save_bytes(data: bytes, key: str) -> None:
    """Write a new binary object (model artifacts). Never overwrites."""
    path = _local(key)
    if path.exists():
        raise FileExistsError(f"object already exists: {key}")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_bytes(data)
    shutil.move(partial, path)
    bucket = get_settings().s3_bucket
    if bucket:
        _s3().upload_file(str(path), bucket, key)
