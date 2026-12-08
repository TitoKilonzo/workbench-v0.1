"""Metadata tables."""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


# JSON None is stored as SQL NULL; PostgreSQL uses jsonb.
_JSON = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class Base(DeclarativeBase):
    # Constraint names follow Prisma's convention (see prisma/schema.prisma).
    metadata = MetaData(naming_convention={
        "pk": "%(table_name)s_pkey",
        "uq": "%(table_name)s_%(column_0_N_name)s_key",
        "ix": "%(table_name)s_%(column_0_N_name)s_idx",
        "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    })
    type_annotation_map = {dict[str, Any]: _JSON, list[Any]: _JSON, dt.datetime: DateTime(True)}


class Entity:
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[dt.datetime] = mapped_column(default=now)


def _fk(target: str) -> ForeignKey:
    return ForeignKey(target, ondelete="CASCADE", onupdate="CASCADE")


def _project_fk() -> Mapped[str]:
    return mapped_column(_fk("projects.id"), index=True)


class User(Entity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    # Granted only from the command line (python -m app.cli make-admin EMAIL).
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=false())


class Project(Entity, Base):
    __tablename__ = "projects"
    name: Mapped[str] = mapped_column(String(120))


class Membership(Base):
    __tablename__ = "memberships"
    project_id: Mapped[str] = mapped_column(
        _fk("projects.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        _fk("users.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(10))


class DatasetVersion(Entity, Base):
    """Immutable: rows are inserted, never updated."""

    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("project_id", "name", "number"),)
    project_id: Mapped[str] = _project_fk()
    name: Mapped[str] = mapped_column(String(120))
    number: Mapped[int]
    storage_key: Mapped[str] = mapped_column(String(200))
    rows: Mapped[int]
    columns: Mapped[list[Any]]
    parent_id: Mapped[str | None] = mapped_column(String(32))
    pipeline: Mapped[dict[str, Any] | None]
    source: Mapped[str | None] = mapped_column(String(300))


class SavedPipeline(Entity, Base):
    __tablename__ = "pipelines"
    project_id: Mapped[str] = _project_fk()
    name: Mapped[str] = mapped_column(String(120))
    definition: Mapped[dict[str, Any]]


class SavedChart(Entity, Base):
    __tablename__ = "charts"
    project_id: Mapped[str] = _project_fk()
    version_id: Mapped[str] = mapped_column(_fk("dataset_versions.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict[str, Any]]


class Job(Entity, Base):
    __tablename__ = "jobs"
    project_id: Mapped[str] = _project_fk()
    kind: Mapped[str] = mapped_column(String(10), default="pipeline")
    status: Mapped[str] = mapped_column(String(10), default="queued")
    request: Mapped[dict[str, Any]]
    error: Mapped[str | None] = mapped_column(Text)
    result_version_id: Mapped[str | None] = mapped_column(String(32))
    result_model_id: Mapped[str | None] = mapped_column(String(32))


class AuditLog(Entity, Base):
    __tablename__ = "audit_log"
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)
    project_id: Mapped[str | None] = mapped_column(String(32), index=True)
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(300), default="")


class Connection(Entity, Base):
    __tablename__ = "connections"
    project_id: Mapped[str] = _project_fk()
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(12))
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int]
    database: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(120))
    password_encrypted: Mapped[str] = mapped_column(Text)
    use_tls: Mapped[bool]


class MlModel(Entity, Base):
    __tablename__ = "ml_models"
    __table_args__ = (UniqueConstraint("project_id", "name", "number"),)
    project_id: Mapped[str] = _project_fk()
    version_id: Mapped[str] = mapped_column(_fk("dataset_versions.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    number: Mapped[int]
    task: Mapped[str] = mapped_column(String(20))
    algorithm: Mapped[str] = mapped_column(String(40))
    target: Mapped[str | None] = mapped_column(String(200))
    features: Mapped[list[Any]]
    report: Mapped[dict[str, Any]]
    artifact_key: Mapped[str | None] = mapped_column(String(200))
    stage: Mapped[str] = mapped_column(String(12), default="candidate")


class Schedule(Entity, Base):
    __tablename__ = "schedules"
    project_id: Mapped[str] = _project_fk()
    created_by: Mapped[str] = mapped_column(_fk("users.id"), index=True)
    connection_id: Mapped[str | None] = mapped_column(_fk("connections.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    query: Mapped[str | None] = mapped_column(Text)
    source_name: Mapped[str | None] = mapped_column(String(120))
    output_name: Mapped[str] = mapped_column(String(120))
    pipeline: Mapped[dict[str, Any]]
    interval_minutes: Mapped[int]
    next_run_at: Mapped[dt.datetime] = mapped_column(index=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    last_status: Mapped[str | None] = mapped_column(Text)


class Comment(Entity, Base):
    __tablename__ = "comments"
    project_id: Mapped[str] = _project_fk()
    user_id: Mapped[str] = mapped_column(_fk("users.id"), index=True)
    version_id: Mapped[str | None] = mapped_column(_fk("dataset_versions.id"), index=True)
    body: Mapped[str] = mapped_column(Text)


class ContactMessage(Entity, Base):
    __tablename__ = "contact_messages"
    __table_args__ = (Index("contact_messages_created_at_idx", "created_at"),)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(320))
    organisation: Mapped[str | None] = mapped_column(String(160))
    topic: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(Text)
