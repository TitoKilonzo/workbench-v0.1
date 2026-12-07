"""Profiling, preview, runs, charts, SQL, exports and reports."""

import json
import re
from typing import Any, Literal

import polars as pl
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app import services
from app.api.deps import CurrentUser, Db, require, version_for
from app.charts.query import ChartSpec, run_chart
from app.core.ratelimit import limit
from app.core.serialize import records
from app.db.models import Job
from app.exports import files, pbip
from app.jobs import worker
from app.pipeline import Pipeline, PipelineError, preview
from app.pipeline.python_export import to_python
from app.profiling.profile import profile
from app.reports import build
from app.sql.sandbox import SqlError, run_sql
from app.storage import store

router = APIRouter(prefix="/api", tags=["analysis"])
PREVIEW_ROWS = 50


class PreviewIn(BaseModel):
    pipeline: Pipeline


class RunIn(PreviewIn):
    output_name: str = Field(min_length=1, max_length=120)


class SqlIn(BaseModel):
    query: str = Field(min_length=1, max_length=20_000)
    tables: dict[str, str] = Field(max_length=10)  # table name -> version id


class SectionIn(BaseModel):
    heading: str = Field(max_length=200)
    narrative: str = Field(default="", max_length=5000)
    chart: ChartSpec | None = None


class ReportIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    format: Literal["pdf", "docx", "pptx"]
    sections: list[SectionIn] = Field(max_length=20)


def _download(data: bytes, filename: str, media: str) -> Response:
    safe = re.sub(r"[^A-Za-z0-9 _.-]", "_", filename)
    return Response(data, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@router.get("/versions/{version_id}/profile")
def get_profile(version_id: str, user: CurrentUser, db: Db) -> dict[str, Any]:
    version = version_for(db, user, version_id, "viewer")
    # Versions never change, so the profile is computed once and cached.
    cache = store.local_path(version.storage_key).with_suffix(".profile.json")
    if cache.exists():
        return dict(json.loads(cache.read_text("utf-8")))
    result = profile(store.scan(version.storage_key).collect())
    cache.write_text(json.dumps(result, default=str), "utf-8")
    return result


@router.post("/versions/{version_id}/preview")
def preview_pipeline(version_id: str, body: PreviewIn, user: CurrentUser,
                     db: Db) -> dict[str, Any]:
    version = version_for(db, user, version_id, "viewer")
    try:
        frame = preview(store.scan(version.storage_key), body.pipeline,
                        services.resolver(db, version.project_id))
    except PipelineError as error:
        raise HTTPException(422, {"message": error.message, "step_id": error.step_id}) from error
    return {
        "columns": [{"name": n, "type": str(t)} for n, t in frame.schema.items()],
        "rows": records(frame.head(PREVIEW_ROWS)),
        "sample_rows": frame.height,
        "sampled": version.rows > 10_000,
    }


@router.post("/versions/{version_id}/run", status_code=202)
def start_run(version_id: str, body: RunIn, user: CurrentUser, db: Db) -> dict[str, str]:
    version = version_for(db, user, version_id, "editor")
    job = Job(project_id=version.project_id, request={
        "version_id": version.id, "output_name": body.output_name,
        "pipeline": body.pipeline.model_dump(mode="json")})
    db.add(job)
    services.audit(db, user.id, "pipeline_run", version.project_id, body.output_name)
    db.commit()
    worker.submit(job.id)
    return {"job_id": job.id}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: CurrentUser, db: Db) -> dict[str, str | None]:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    require(db, user, job.project_id, "viewer")
    return {"status": job.status, "error": job.error,
            "result_version_id": job.result_version_id,
            "result_model_id": job.result_model_id}


@router.post("/versions/{version_id}/chart")
def chart(version_id: str, spec: ChartSpec, user: CurrentUser, db: Db) -> dict[str, Any]:
    version = version_for(db, user, version_id, "viewer")
    try:
        return run_chart(store.scan(version.storage_key), spec)
    except (ValueError, pl.exceptions.PolarsError) as error:
        raise HTTPException(422, str(error)) from error


@router.post("/projects/{project_id}/sql")
def sql(project_id: str, body: SqlIn, user: CurrentUser, db: Db) -> dict[str, Any]:
    # Editors only: queries can return raw rows and consume server resources.
    require(db, user, project_id, "editor")
    limit(f"sql:{user.id}", 30)
    tables = {}
    for name, version_id in body.tables.items():
        version = version_for(db, user, version_id, "viewer")
        if version.project_id != project_id:
            raise HTTPException(422, "dataset version is not in this project")
        tables[name] = store.local_path(version.storage_key)
    services.audit(db, user.id, "sql_query", project_id, body.query)
    db.commit()
    try:
        return run_sql(body.query, tables)
    except SqlError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/versions/{version_id}/export/{kind}")
def export(version_id: str, kind: Literal["csv", "xlsx", "parquet", "powerbi", "pbip"],
           user: CurrentUser, db: Db) -> Response:
    version = version_for(db, user, version_id, "viewer")
    frame = store.scan(version.storage_key).collect()
    stem = f"{version.name}_v{version.number}"
    services.audit(db, user.id, "export", version.project_id, f"{kind}: {stem}")
    db.commit()
    try:
        if kind == "csv":
            return _download(files.to_csv(frame), f"{stem}.csv", "text/csv")
        if kind == "parquet":
            return _download(files.to_parquet(frame), f"{stem}.parquet",
                             "application/octet-stream")
        if kind == "pbip":
            return _download(pbip.to_pbip(frame, version.name), f"{stem}_pbip.zip",
                             "application/zip")
        if kind == "powerbi":
            return _download(files.to_powerbi_bundle(frame, version.name),
                             f"{stem}_powerbi.zip", "application/zip")
        return _download(
            files.to_excel(frame, version.name), f"{stem}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except files.ExportError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/versions/{version_id}/python")
def python_script(version_id: str, body: PreviewIn, user: CurrentUser, db: Db) -> Response:
    version_for(db, user, version_id, "viewer")
    return _download(to_python(body.pipeline).encode(), "pipeline.py", "text/x-python")


@router.post("/versions/{version_id}/report")
def report(version_id: str, body: ReportIn, user: CurrentUser, db: Db) -> Response:
    version = version_for(db, user, version_id, "viewer")
    source = store.scan(version.storage_key)
    try:
        sections = [
            build.Section(s.heading, s.narrative,
                          run_chart(source, s.chart)["data"]
                          if s.chart and s.chart.type not in ("scatter",) else [])
            for s in body.sections
        ]
    except (ValueError, pl.exceptions.PolarsError) as error:
        raise HTTPException(422, str(error)) from error
    frame = source.collect()
    document = build.Report(
        body.title, frame.height,
        [(n, str(t), frame[n].null_count()) for n, t in frame.schema.items()], sections)
    render = {"pdf": build.to_pdf, "docx": build.to_docx, "pptx": build.to_pptx}[body.format]
    services.audit(db, user.id, "report", version.project_id, body.format)
    db.commit()
    return _download(render(document), f"report.{body.format}", "application/octet-stream")
