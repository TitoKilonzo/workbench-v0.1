"""Projects, members, uploads, saved pipelines and charts."""

import tempfile
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import services
from app.api.deps import CurrentUser, Db, require, version_for
from app.charts.query import ChartSpec
from app.core.config import get_settings
from app.db.models import (
    DatasetVersion,
    Membership,
    Project,
    SavedChart,
    SavedPipeline,
    User,
)
from app.ingestion.readers import IngestionError, read_file
from app.pipeline import Pipeline

router = APIRouter(prefix="/api", tags=["projects"])
Page = Query(default=0, ge=0)
Size = Query(default=50, ge=1, le=200)


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ProjectOut(BaseModel):
    id: str
    name: str
    role: str


class MemberIn(BaseModel):
    email: str
    role: Literal["viewer", "editor", "owner"]


class VersionOut(BaseModel):
    id: str
    name: str
    number: int
    rows: int
    columns: list[dict[str, str]]
    parent_id: str | None
    source: str | None
    created_at: str


class PipelineIn(NameIn):
    definition: Pipeline


class ChartIn(NameIn):
    version_id: str
    spec: ChartSpec


def version_out(v: DatasetVersion) -> VersionOut:
    return VersionOut(id=v.id, name=v.name, number=v.number, rows=v.rows,
                      columns=v.columns, parent_id=v.parent_id, source=v.source,
                      created_at=v.created_at.isoformat())


@router.get("/projects")
def list_projects(user: CurrentUser, db: Db, page: int = Page,
                  size: int = Size) -> list[ProjectOut]:
    rows = db.execute(
        select(Project, Membership.role).join(Membership, Membership.project_id == Project.id)
        .where(Membership.user_id == user.id)
        .order_by(Project.created_at.desc()).offset(page * size).limit(size))
    return [ProjectOut(id=p.id, name=p.name, role=role) for p, role in rows]


@router.get("/projects/{project_id}")
def get_project(project_id: str, user: CurrentUser, db: Db) -> ProjectOut:
    require(db, user, project_id, "viewer")
    project = db.get(Project, project_id)
    membership = db.get(Membership, (project_id, user.id))
    if project is None or membership is None:
        raise HTTPException(404, "project not found")
    return ProjectOut(id=project.id, name=project.name, role=membership.role)


@router.post("/projects", status_code=201)
def create_project(body: NameIn, user: CurrentUser, db: Db) -> ProjectOut:
    project = Project(name=body.name)
    db.add(project)
    db.flush()
    db.add(Membership(project_id=project.id, user_id=user.id, role="owner"))
    services.audit(db, user.id, "project_create", project.id)
    db.commit()
    return ProjectOut(id=project.id, name=project.name, role="owner")


@router.put("/projects/{project_id}/members", status_code=204)
def set_member(project_id: str, body: MemberIn, user: CurrentUser, db: Db) -> None:
    require(db, user, project_id, "owner")
    other = db.scalar(select(User).where(User.email == body.email.lower()))
    if other is None:
        raise HTTPException(404, "no account with that email")
    if other.id == user.id and body.role != "owner":
        owners = db.scalar(select(func.count()).select_from(Membership).where(
            Membership.project_id == project_id, Membership.role == "owner"))
        if (owners or 0) < 2:
            raise HTTPException(409, "a project needs at least one owner")
    db.merge(Membership(project_id=project_id, user_id=other.id, role=body.role))
    services.audit(db, user.id, "member_set", project_id, f"{other.email}: {body.role}")
    db.commit()


@router.get("/projects/{project_id}/members")
def list_members(project_id: str, user: CurrentUser, db: Db) -> list[dict[str, str]]:
    require(db, user, project_id, "viewer")
    rows = db.execute(
        select(User.email, Membership.role).join(Membership, Membership.user_id == User.id)
        .where(Membership.project_id == project_id).order_by(User.email).limit(200))
    return [{"email": email, "role": role} for email, role in rows]


@router.post("/projects/{project_id}/datasets", status_code=201)
def upload(project_id: str, file: UploadFile, user: CurrentUser, db: Db) -> VersionOut:
    require(db, user, project_id, "editor")
    filename = Path(file.filename or "upload").name
    maximum = get_settings().max_upload_mb * 1024 * 1024
    with tempfile.NamedTemporaryFile() as temp:
        size = 0
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > maximum:
                raise HTTPException(413, f"file exceeds {get_settings().max_upload_mb} MB")
            temp.write(chunk)
        temp.flush()
        try:
            frame = read_file(Path(temp.name), filename)
        except IngestionError as error:
            raise HTTPException(422, str(error)) from error
    name = Path(filename).stem[:120] or "dataset"
    version = services.create_version(db, project_id, name, frame,
                                      source=f"upload: {filename}")
    services.audit(db, user.id, "dataset_upload", project_id, filename)
    db.commit()
    return version_out(version)


@router.get("/projects/{project_id}/datasets")
def list_datasets(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                  size: int = Size) -> list[VersionOut]:
    require(db, user, project_id, "viewer")
    rows = db.scalars(
        select(DatasetVersion).where(DatasetVersion.project_id == project_id)
        .order_by(DatasetVersion.created_at.desc()).offset(page * size).limit(size))
    return [version_out(v) for v in rows]


@router.post("/projects/{project_id}/pipelines", status_code=201)
def save_pipeline(project_id: str, body: PipelineIn, user: CurrentUser,
                  db: Db) -> dict[str, str]:
    require(db, user, project_id, "editor")
    row = SavedPipeline(project_id=project_id, name=body.name,
                        definition=body.definition.model_dump(mode="json"))
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.get("/projects/{project_id}/pipelines")
def list_pipelines(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                   size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "viewer")
    rows = db.scalars(
        select(SavedPipeline).where(SavedPipeline.project_id == project_id)
        .order_by(SavedPipeline.created_at.desc()).offset(page * size).limit(size))
    return [{"id": r.id, "name": r.name, "definition": r.definition} for r in rows]


@router.post("/projects/{project_id}/charts", status_code=201)
def save_chart(project_id: str, body: ChartIn, user: CurrentUser, db: Db) -> dict[str, str]:
    require(db, user, project_id, "editor")
    if version_for(db, user, body.version_id, "viewer").project_id != project_id:
        raise HTTPException(422, "dataset version is not in this project")
    row = SavedChart(project_id=project_id, version_id=body.version_id, name=body.name,
                     spec=body.spec.model_dump(mode="json"))
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.get("/projects/{project_id}/charts")
def list_charts(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "viewer")
    rows = db.scalars(
        select(SavedChart).where(SavedChart.project_id == project_id)
        .order_by(SavedChart.created_at).offset(page * size).limit(size))
    return [{"id": r.id, "name": r.name, "version_id": r.version_id, "spec": r.spec}
            for r in rows]


@router.delete("/charts/{chart_id}", status_code=204)
def delete_chart(chart_id: str, user: CurrentUser, db: Db) -> None:
    chart = db.get(SavedChart, chart_id)
    if chart is None:
        raise HTTPException(404, "chart not found")
    require(db, user, chart.project_id, "editor")
    db.delete(chart)
    db.commit()
