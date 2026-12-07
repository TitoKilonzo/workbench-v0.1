"""Connections, modeling, registry, schedules, comments and lineage."""

import datetime as dt
from typing import Any, Literal, Self

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import services
from app.api.deps import CurrentUser, Db, require, version_for
from app.core.crypto import CryptoError, encrypt
from app.core.ratelimit import limit
from app.db.models import (
    Comment,
    Connection,
    DatasetVersion,
    Job,
    Membership,
    MlModel,
    Schedule,
    User,
    now,
)
from app.ingestion.connectors import check_host
from app.ingestion.readers import IngestionError
from app.jobs import worker
from app.pipeline import Pipeline

router = APIRouter(prefix="/api", tags=["platform"])
Page = Query(default=0, ge=0)
Size = Query(default=50, ge=1, le=200)
Name = Field(min_length=1, max_length=120)


def _start(db: Session, user: User, project_id: str, kind: str,
           request: dict[str, Any]) -> dict[str, str]:
    limit(f"jobs:{user.id}", 30)
    job = Job(project_id=project_id, kind=kind, request=request)
    db.add(job)
    services.audit(db, user.id, f"job_{kind}", project_id)
    db.commit()
    worker.submit(job.id)
    return {"job_id": job.id}


# Connections -----------------------------------------------------------------

class ConnectionIn(BaseModel):
    name: str = Name
    kind: Literal["postgresql", "mysql"]
    host: str = Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9._:-]+$")
    port: int = Field(ge=1, le=65535)
    database: str = Name
    username: str = Name
    password: str = Field(max_length=500)
    use_tls: bool = True


class ImportIn(BaseModel):
    query: str = Field(min_length=1, max_length=20_000)
    output_name: str = Name


def _connection(db: Session, user: User, connection_id: str,
                role: Literal["editor", "owner"]) -> Connection:
    row = db.get(Connection, connection_id)
    if row is None:
        raise HTTPException(404, "connection not found")
    require(db, user, row.project_id, role)
    return row


@router.get("/projects/{project_id}/connections")
def list_connections(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                     size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "editor")
    rows = db.scalars(select(Connection).where(Connection.project_id == project_id)
                      .order_by(Connection.name).offset(page * size).limit(size))
    # The password is never returned.
    return [{"id": r.id, "name": r.name, "kind": r.kind, "host": r.host, "port": r.port,
             "database": r.database, "username": r.username} for r in rows]


@router.post("/projects/{project_id}/connections", status_code=201)
def create_connection(project_id: str, body: ConnectionIn, user: CurrentUser,
                      db: Db) -> dict[str, str]:
    require(db, user, project_id, "owner")
    try:
        check_host(body.host)
        secret = encrypt(body.password)
    except (IngestionError, CryptoError) as error:
        raise HTTPException(422, str(error)) from error
    row = Connection(project_id=project_id, password_encrypted=secret,
                     **body.model_dump(exclude={"password"}))
    db.add(row)
    services.audit(db, user.id, "connection_create", project_id, f"{body.kind} {body.host}")
    db.commit()
    return {"id": row.id}


@router.delete("/connections/{connection_id}", status_code=204)
def delete_connection(connection_id: str, user: CurrentUser, db: Db) -> None:
    row = _connection(db, user, connection_id, "owner")
    services.audit(db, user.id, "connection_delete", row.project_id, row.name)
    db.delete(row)
    db.commit()


@router.post("/connections/{connection_id}/import", status_code=202)
def import_query(connection_id: str, body: ImportIn, user: CurrentUser,
                 db: Db) -> dict[str, str]:
    row = _connection(db, user, connection_id, "editor")
    return _start(db, user, row.project_id, "import",
                  {"connection_id": row.id, **body.model_dump()})


# Modeling and registry -------------------------------------------------------

class TrainIn(BaseModel):
    name: str = Name
    task: Literal["regression", "classification", "clustering"]
    features: list[str] = Field(min_length=1, max_length=100)
    target: str | None = None
    algorithm: Literal["auto", "baseline", "linear", "random_forest", "lightgbm",
                       "kmeans"] = "auto"
    clusters: int | None = Field(default=None, ge=2, le=20)


class ForecastIn(BaseModel):
    name: str = Name
    date: str
    value: str
    frequency: Literal["day", "week", "month"]
    horizon: int = Field(ge=1, le=366)
    aggregation: Literal["sum", "mean"] = "sum"


class PredictIn(BaseModel):
    version_id: str
    output_name: str = Name


class StageIn(BaseModel):
    stage: Literal["candidate", "production", "archived"]


@router.post("/versions/{version_id}/train", status_code=202)
def train_model(version_id: str, body: TrainIn, user: CurrentUser, db: Db) -> dict[str, str]:
    version = version_for(db, user, version_id, "editor")
    return _start(db, user, version.project_id, "train",
                  {"version_id": version.id, **body.model_dump()})


@router.post("/versions/{version_id}/forecast", status_code=202)
def forecast_series(version_id: str, body: ForecastIn, user: CurrentUser,
                    db: Db) -> dict[str, str]:
    version = version_for(db, user, version_id, "editor")
    return _start(db, user, version.project_id, "forecast",
                  {"version_id": version.id, **body.model_dump()})


def _model(db: Session, user: User, model_id: str) -> MlModel:
    model = db.get(MlModel, model_id)
    if model is None:
        raise HTTPException(404, "model not found")
    require(db, user, model.project_id, "editor")
    return model


@router.get("/projects/{project_id}/models")
def list_models(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "viewer")
    rows = db.scalars(select(MlModel).where(MlModel.project_id == project_id)
                      .order_by(MlModel.created_at.desc()).offset(page * size).limit(size))
    return [{"id": m.id, "name": m.name, "number": m.number, "task": m.task,
             "algorithm": m.algorithm, "target": m.target, "features": m.features,
             "report": m.report, "stage": m.stage, "version_id": m.version_id,
             "can_predict": m.artifact_key is not None} for m in rows]


@router.post("/models/{model_id}/stage", status_code=204)
def set_stage(model_id: str, body: StageIn, user: CurrentUser, db: Db) -> None:
    model = _model(db, user, model_id)
    if body.stage == "production":  # one production version per model name
        db.execute(update(MlModel).where(
            MlModel.project_id == model.project_id, MlModel.name == model.name,
            MlModel.stage == "production").values(stage="candidate"))
        db.refresh(model)
    model.stage = body.stage
    services.audit(db, user.id, "model_stage", model.project_id,
                   f"{model.name} v{model.number}: {body.stage}")
    db.commit()


@router.post("/models/{model_id}/predict", status_code=202)
def predict(model_id: str, body: PredictIn, user: CurrentUser, db: Db) -> dict[str, str]:
    model = _model(db, user, model_id)
    if version_for(db, user, body.version_id, "viewer").project_id != model.project_id:
        raise HTTPException(422, "dataset version is not in this project")
    return _start(db, user, model.project_id, "predict",
                  {"model_id": model.id, **body.model_dump()})


# Schedules -------------------------------------------------------------------

class ScheduleIn(BaseModel):
    name: str = Name
    connection_id: str | None = None
    query: str | None = Field(default=None, max_length=20_000)
    source_name: str | None = Field(default=None, max_length=120)
    output_name: str = Name
    pipeline: Pipeline
    interval_minutes: int = Field(ge=15, le=60 * 24 * 31)

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if bool(self.connection_id) == bool(self.source_name):
            raise ValueError("choose either a connection or a source dataset")
        if self.connection_id and not self.query:
            raise ValueError("a connection schedule needs a query")
        if self.output_name == self.source_name:
            raise ValueError("the output name must differ from the source dataset")
        return self


class EnabledIn(BaseModel):
    enabled: bool


def _schedule(db: Session, user: User, schedule_id: str) -> Schedule:
    row = db.get(Schedule, schedule_id)
    if row is None:
        raise HTTPException(404, "schedule not found")
    require(db, user, row.project_id, "editor")
    return row


@router.get("/projects/{project_id}/schedules")
def list_schedules(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                   size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "viewer")
    rows = db.scalars(select(Schedule).where(Schedule.project_id == project_id)
                      .order_by(Schedule.created_at).offset(page * size).limit(size))
    return [{"id": r.id, "name": r.name, "enabled": r.enabled, "output_name": r.output_name,
             "interval_minutes": r.interval_minutes, "last_status": r.last_status,
             "next_run_at": r.next_run_at.isoformat()} for r in rows]


@router.post("/projects/{project_id}/schedules", status_code=201)
def create_schedule(project_id: str, body: ScheduleIn, user: CurrentUser,
                    db: Db) -> dict[str, str]:
    require(db, user, project_id, "editor")
    if body.connection_id:
        if _connection(db, user, body.connection_id, "editor").project_id != project_id:
            raise HTTPException(422, "connection is not in this project")
    count = db.scalar(select(func.count()).select_from(Schedule)
                      .where(Schedule.project_id == project_id)) or 0
    if count >= 50:
        raise HTTPException(409, "a project can have at most 50 schedules")
    values = body.model_dump(exclude={"pipeline"})
    row = Schedule(project_id=project_id, created_by=user.id, next_run_at=now(),
                   pipeline=body.pipeline.model_dump(mode="json"), **values)
    db.add(row)
    services.audit(db, user.id, "schedule_create", project_id, body.name)
    db.commit()
    return {"id": row.id}


@router.patch("/schedules/{schedule_id}", status_code=204)
def toggle_schedule(schedule_id: str, body: EnabledIn, user: CurrentUser, db: Db) -> None:
    row = _schedule(db, user, schedule_id)
    row.enabled = body.enabled
    if body.enabled:
        # Whoever re-enables a schedule becomes responsible for it.
        row.created_by = user.id
        row.next_run_at = now() + dt.timedelta(minutes=row.interval_minutes)
    db.commit()


@router.delete("/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: str, user: CurrentUser, db: Db) -> None:
    row = _schedule(db, user, schedule_id)
    services.audit(db, user.id, "schedule_delete", row.project_id, row.name)
    db.delete(row)
    db.commit()


# Collaboration ---------------------------------------------------------------

class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    version_id: str | None = None


@router.get("/projects/{project_id}/comments")
def list_comments(project_id: str, user: CurrentUser, db: Db, page: int = Page,
                  size: int = Size) -> list[dict[str, Any]]:
    require(db, user, project_id, "viewer")
    rows = db.execute(
        select(Comment, User.email).join(User, User.id == Comment.user_id)
        .where(Comment.project_id == project_id)
        .order_by(Comment.created_at.desc()).offset(page * size).limit(size))
    return [{"id": c.id, "body": c.body, "email": email, "version_id": c.version_id,
             "created_at": c.created_at.isoformat(), "mine": c.user_id == user.id}
            for c, email in rows]


@router.post("/projects/{project_id}/comments", status_code=201)
def add_comment(project_id: str, body: CommentIn, user: CurrentUser,
                db: Db) -> dict[str, str]:
    require(db, user, project_id, "viewer")
    limit(f"comment:{user.id}", 30)
    if body.version_id:
        if version_for(db, user, body.version_id, "viewer").project_id != project_id:
            raise HTTPException(422, "dataset version is not in this project")
    row = Comment(project_id=project_id, user_id=user.id, **body.model_dump())
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: str, user: CurrentUser, db: Db) -> None:
    row = db.get(Comment, comment_id)
    if row is None:
        raise HTTPException(404, "comment not found")
    require(db, user, row.project_id, "viewer" if row.user_id == user.id else "owner")
    services.audit(db, user.id, "comment_delete", row.project_id)
    db.delete(row)
    db.commit()


@router.delete("/projects/{project_id}/members/{email}", status_code=204)
def remove_member(project_id: str, email: str, user: CurrentUser, db: Db) -> None:
    require(db, user, project_id, "owner")
    other = db.scalar(select(User).where(User.email == email.lower()))
    membership = db.get(Membership, (project_id, other.id)) if other else None
    if membership is None:
        raise HTTPException(404, "member not found")
    if membership.role == "owner":
        owners = db.scalar(select(func.count()).select_from(Membership).where(
            Membership.project_id == project_id, Membership.role == "owner")) or 0
        if owners < 2:
            raise HTTPException(409, "a project needs at least one owner")
    db.delete(membership)
    services.audit(db, user.id, "member_remove", project_id, email)
    db.commit()


# Lineage ---------------------------------------------------------------------

@router.get("/projects/{project_id}/lineage")
def lineage(project_id: str, user: CurrentUser, db: Db) -> dict[str, Any]:
    require(db, user, project_id, "viewer")
    versions = db.scalars(
        select(DatasetVersion).where(DatasetVersion.project_id == project_id)
        .order_by(DatasetVersion.created_at.desc()).limit(300)).all()
    models = db.scalars(
        select(MlModel).where(MlModel.project_id == project_id)
        .order_by(MlModel.created_at.desc()).limit(100)).all()
    nodes = [{"id": v.id, "kind": "dataset", "label": f"{v.name} v{v.number}",
              "detail": v.source or f"{v.rows:,} rows"} for v in reversed(versions)]
    nodes += [{"id": m.id, "kind": "model", "label": f"{m.name} v{m.number}",
               "detail": f"{m.task}: {m.algorithm}"} for m in reversed(models)]
    known = {str(n["id"]) for n in nodes}
    edges: list[dict[str, str]] = []
    for v in versions:
        steps = (v.pipeline or {}).get("steps", [])
        active = [s for s in steps if s.get("enabled", True)]
        if v.parent_id:
            label = f"{len(active)} steps" if v.pipeline else (v.source or "derived")
            edges.append({"source": v.parent_id, "target": v.id, "label": label[:40]})
        edges += [{"source": s["dataset_version_id"], "target": v.id, "label": "join"}
                  for s in active if s["op"] == "join"]
    edges += [{"source": m.version_id, "target": m.id, "label": "trained on"} for m in models]
    return {"nodes": nodes,
            "edges": [e for e in edges if e["source"] in known and e["target"] in known]}
