"""Full pipeline runs. Celery when Redis is configured, inline otherwise."""

import logging
import os

from celery import Celery
from sqlalchemy.orm import Session

from app import services
from app.db.models import DatasetVersion, Job
from app.db.session import get_engine
from app.pipeline import Pipeline, PipelineError, run
from app.storage import store

log = logging.getLogger(__name__)
celery = Celery("workbench", broker=os.environ.get("WB_REDIS_URL"))
celery.conf.update(task_time_limit=900, worker_prefetch_multiplier=1, task_acks_late=True)


def execute(job_id: str) -> None:
    with Session(get_engine(), expire_on_commit=False) as session:
        job = session.get(Job, job_id)
        if job is None or job.status == "done":
            return
        job.status = "running"
        session.commit()
        try:
            source = session.get(DatasetVersion, job.request["version_id"])
            if source is None or source.project_id != job.project_id:
                raise PipelineError("source dataset version not found")
            pipeline = Pipeline.model_validate(job.request["pipeline"])
            frame = run(store.scan(source.storage_key), pipeline,
                        services.resolver(session, job.project_id))
            version = services.create_version(
                session, job.project_id, job.request["output_name"], frame,
                parent_id=source.id, pipeline=job.request["pipeline"])
            job.result_version_id, job.status = version.id, "done"
        except PipelineError as error:
            session.rollback()
            job.status, job.error = "failed", str(error)
        except Exception:
            log.exception("job %s crashed", job_id)
            session.rollback()
            job.status, job.error = "failed", "unexpected error; see worker logs"
        session.commit()


@celery.task(name="run_pipeline")  # type: ignore[untyped-decorator,unused-ignore]
def run_pipeline(job_id: str) -> None:
    execute(job_id)
