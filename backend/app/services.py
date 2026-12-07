"""Operations shared by the API and the background worker."""

import polars as pl
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, DatasetVersion, new_id
from app.pipeline.compiler import DatasetResolver
from app.storage import store


def audit(session: Session, user_id: str | None, action: str,
          project_id: str | None = None, detail: str = "") -> None:
    session.add(AuditLog(user_id=user_id, action=action, project_id=project_id,
                         detail=detail[:300]))


def resolver(session: Session, project_id: str) -> DatasetResolver:
    """Joins may only read dataset versions belonging to the same project."""

    def resolve(version_id: str) -> pl.LazyFrame:
        version = session.get(DatasetVersion, version_id)
        if version is None or version.project_id != project_id:
            raise ValueError(f"dataset version '{version_id}' is not in this project")
        return store.scan(version.storage_key)

    return resolve


def create_version(session: Session, project_id: str, name: str, frame: pl.DataFrame,
                   parent_id: str | None = None,
                   pipeline: dict[str, object] | None = None,
                   source: str | None = None) -> DatasetVersion:
    latest = session.scalar(
        select(func.max(DatasetVersion.number)).where(
            DatasetVersion.project_id == project_id, DatasetVersion.name == name))
    version_id = new_id()
    key = f"{project_id}/{version_id}.parquet"
    store.save(frame, key)
    version = DatasetVersion(
        id=version_id, project_id=project_id, name=name, number=(latest or 0) + 1,
        storage_key=key, rows=frame.height, parent_id=parent_id, pipeline=pipeline,
        source=source[:300] if source else None,
        columns=[{"name": n, "type": str(t)} for n, t in frame.schema.items()])
    session.add(version)
    session.flush()
    return version
