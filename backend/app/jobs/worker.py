"""Background jobs and the scheduler. Celery with Redis; inline without it."""

import datetime as dt
import logging
import os
from typing import Any

from celery import Celery
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import services
from app.core.config import get_settings
from app.core.crypto import CryptoError, decrypt
from app.db.models import (
    Connection,
    DatasetVersion,
    Job,
    Membership,
    MlModel,
    Schedule,
    new_id,
    now,
)
from app.db.session import get_engine
from app.ingestion import connectors
from app.ingestion.readers import IngestionError
from app.pipeline import Pipeline, PipelineError, run
from app.storage import store

log = logging.getLogger(__name__)
celery = Celery("workbench", broker=os.environ.get("WB_REDIS_URL"))
celery.conf.update(
    task_time_limit=900, worker_prefetch_multiplier=1, task_acks_late=True,
    beat_schedule={"tick": {"task": "tick", "schedule": 60.0}},
)


class JobError(Exception):
    """A failure with a message that is safe to show the user."""


def _source(session: Session, project_id: str, version_id: str) -> DatasetVersion:
    version = session.get(DatasetVersion, version_id)
    if version is None or version.project_id != project_id:
        raise JobError("source dataset version not found")
    return version


def _import(session: Session, project_id: str, connection_id: str, query: str,
            name: str) -> DatasetVersion:
    row = session.get(Connection, connection_id)
    if row is None or row.project_id != project_id:
        raise JobError("connection not found")
    target = connectors.Target(
        kind=row.kind, host=row.host, port=row.port, database=row.database,
        username=row.username, password=decrypt(row.password_encrypted), use_tls=row.use_tls)
    frame = connectors.fetch(target, query)
    return services.create_version(session, project_id, name, frame,
                                   source=f"connection: {row.name}")


def _transform(session: Session, source: DatasetVersion, definition: dict[str, Any],
               name: str) -> DatasetVersion:
    pipeline = Pipeline.model_validate(definition)
    frame = run(store.scan(source.storage_key), pipeline,
                services.resolver(session, source.project_id))
    return services.create_version(session, source.project_id, name, frame,
                                   parent_id=source.id, pipeline=definition)


def _register(session: Session, project_id: str, version_id: str, name: str, task: str,
              algorithm: str, target: str | None, features: list[str],
              report: dict[str, Any], artifact: bytes | None) -> MlModel:
    latest = session.scalar(select(func.max(MlModel.number)).where(
        MlModel.project_id == project_id, MlModel.name == name))
    model_id = new_id()
    key = f"{project_id}/models/{model_id}.joblib" if artifact else None
    if artifact and key:
        store.save_bytes(artifact, key)
    model = MlModel(
        id=model_id, project_id=project_id, version_id=version_id, name=name,
        number=(latest or 0) + 1, task=task, algorithm=algorithm, target=target,
        features=features, report=report, artifact_key=key)
    session.add(model)
    session.flush()
    return model


def _perform(session: Session, job: Job) -> None:
    request, project_id = job.request, job.project_id
    if job.kind == "import":
        job.result_version_id = _import(
            session, project_id, request["connection_id"], request["query"],
            request["output_name"]).id
        return
    source = _source(session, project_id, request["version_id"])
    if job.kind == "pipeline":
        job.result_version_id = _transform(
            session, source, request["pipeline"], request["output_name"]).id
        return

    # Imported here so the API starts without loading the modeling libraries.
    from app.modeling import forecast, train

    frame = store.scan(source.storage_key).collect()
    try:
        if job.kind == "train":
            trained = train.train(
                frame, request["task"], request["features"], request["target"],
                request["algorithm"], request["clusters"])
            job.result_model_id = _register(
                session, project_id, source.id, request["name"], request["task"],
                trained.algorithm,
                None if request["task"] == "clustering" else request["target"],
                request["features"], trained.report, trained.artifact).id
        elif job.kind == "forecast":
            report, result = forecast.forecast(
                frame, request["date"], request["value"], request["frequency"],
                request["horizon"], request["aggregation"])
            job.result_model_id = _register(
                session, project_id, source.id, request["name"], "forecast", "AutoETS",
                request["value"], [request["date"]], report, None).id
            job.result_version_id = services.create_version(
                session, project_id, f"{request['name']}_forecast"[:120], result,
                parent_id=source.id, source="forecast").id
        elif job.kind == "predict":
            model = session.get(MlModel, request["model_id"])
            if model is None or model.project_id != project_id or not model.artifact_key:
                raise JobError("model not found or cannot score data")
            scored = train.predict(store.local_path(model.artifact_key).read_bytes(), frame)
            job.result_version_id = services.create_version(
                session, project_id, request["output_name"], scored, parent_id=source.id,
                source=f"model: {model.name} v{model.number}").id
        else:
            raise JobError(f"unknown job kind: {job.kind}")
    except train.ModelError as error:
        raise JobError(str(error)) from error
    except ValueError as error:
        raise JobError(f"modeling failed: {error}") from error


EXPECTED = (JobError, PipelineError, IngestionError, CryptoError)


def execute(job_id: str) -> None:
    with Session(get_engine(), expire_on_commit=False) as session:
        job = session.get(Job, job_id)
        if job is None or job.status in ("done", "failed"):
            return
        job.status = "running"
        session.commit()
        try:
            _perform(session, job)
            job.status = "done"
            session.commit()
        except EXPECTED as error:
            _fail(session, job_id, str(error))
        except Exception:
            log.exception("job %s crashed", job_id)
            _fail(session, job_id, "unexpected error; see worker logs")


def _fail(session: Session, job_id: str, message: str) -> None:
    session.rollback()
    job = session.get(Job, job_id)
    if job is not None:
        job.status, job.error = "failed", message
        session.commit()


def claim_due(session: Session) -> list[str]:
    """Take due schedules and advance them, so two ticks cannot run one twice."""
    due = session.scalars(
        select(Schedule).where(Schedule.enabled, Schedule.next_run_at <= now())
        .order_by(Schedule.next_run_at).limit(100).with_for_update(skip_locked=True)).all()
    for item in due:
        item.next_run_at = now() + dt.timedelta(minutes=item.interval_minutes)
    ids = [item.id for item in due]
    session.commit()
    return ids


def execute_schedule(schedule_id: str) -> None:
    with Session(get_engine(), expire_on_commit=False) as session:
        item = session.get(Schedule, schedule_id)
        if item is None or not item.enabled:
            return
        member = session.get(Membership, (item.project_id, item.created_by))
        if member is None or member.role == "viewer":
            item.enabled, item.last_status = False, "disabled: creator lost edit access"
            session.commit()
            return
        try:
            if item.connection_id:
                source = _import(session, item.project_id, item.connection_id,
                                 item.query or "", f"{item.output_name}_source"[:120])
            else:
                latest = session.scalar(
                    select(DatasetVersion).where(
                        DatasetVersion.project_id == item.project_id,
                        DatasetVersion.name == item.source_name)
                    .order_by(DatasetVersion.number.desc()).limit(1))
                if latest is None:
                    raise JobError(f"no dataset named {item.source_name}")
                source = latest
            version = _transform(session, source, item.pipeline, item.output_name)
            item.last_status = f"ok at {now():%Y-%m-%d %H:%M} UTC: version {version.number}"
            session.commit()
        except Exception as error:
            if not isinstance(error, EXPECTED):
                log.exception("schedule %s crashed", schedule_id)
            session.rollback()
            item = session.get(Schedule, schedule_id)
            if item is not None:
                message = str(error) if isinstance(error, EXPECTED) else "unexpected error"
                item.last_status = f"failed at {now():%Y-%m-%d %H:%M} UTC: {message}"
                session.commit()


def submit(job_id: str) -> None:
    if get_settings().redis_url:
        run_job.delay(job_id)
    else:
        execute(job_id)


@celery.task(name="run_job")  # type: ignore[untyped-decorator,unused-ignore]
def run_job(job_id: str) -> None:
    execute(job_id)


@celery.task(name="run_schedule")  # type: ignore[untyped-decorator,unused-ignore]
def run_schedule(schedule_id: str) -> None:
    execute_schedule(schedule_id)


@celery.task(name="tick")  # type: ignore[untyped-decorator,unused-ignore]
def tick() -> None:
    with Session(get_engine()) as session:
        due = claim_due(session)
    for schedule_id in due:
        run_schedule.delay(schedule_id)
