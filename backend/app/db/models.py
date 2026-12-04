"""Metadata tables."""

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON, dt.datetime: DateTime(True)}


class Entity:
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    created_at: Mapped[dt.datetime] = mapped_column(default=now)


def _project_fk() -> Mapped[str]:
    return mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)


class User(Entity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))


class Project(Entity, Base):
    __tablename__ = "projects"
    name: Mapped[str] = mapped_column(String(120))


class Membership(Base):
    __tablename__ = "memberships"
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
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


class SavedPipeline(Entity, Base):
    __tablename__ = "pipelines"
    project_id: Mapped[str] = _project_fk()
    name: Mapped[str] = mapped_column(String(120))
    definition: Mapped[dict[str, Any]]


class SavedChart(Entity, Base):
    __tablename__ = "charts"
    project_id: Mapped[str] = _project_fk()
    version_id: Mapped[str] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    spec: Mapped[dict[str, Any]]


class Job(Entity, Base):
    __tablename__ = "jobs"
    project_id: Mapped[str] = _project_fk()
    status: Mapped[str] = mapped_column(String(10), default="queued")
    request: Mapped[dict[str, Any]]
    error: Mapped[str | None] = mapped_column(Text)
    result_version_id: Mapped[str | None] = mapped_column(String(32))


class AuditLog(Entity, Base):
    __tablename__ = "audit_log"
    user_id: Mapped[str | None] = mapped_column(String(32), index=True)
    project_id: Mapped[str | None] = mapped_column(String(32), index=True)
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[str] = mapped_column(String(300), default="")
