"""Public contact form, administrator inbox and the project overview."""

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import CurrentAdmin, CurrentUser, Db, require
from app.core.ratelimit import limit
from app.db.models import (
    AuditLog,
    Connection,
    ContactMessage,
    DatasetVersion,
    MlModel,
    SavedChart,
    SavedPipeline,
    Schedule,
    User,
)
from app.services import audit

router = APIRouter(prefix="/api", tags=["site"])


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    organisation: str | None = Field(default=None, max_length=160)
    topic: Literal["general", "deployment", "feature", "issue"]
    message: str = Field(min_length=10, max_length=5000)
    website: str = Field(default="", max_length=200)  # hidden field that only bots fill in


@router.post("/contact", status_code=201)
def send_message(body: ContactIn, request: Request, db: Db) -> dict[str, str]:
    address = request.client.host if request.client else "unknown"
    limit(f"contact:{address}", 5, 3600)
    limit("contact:all", 300, 3600)  # one flood cannot fill the database
    if body.website:
        return {"status": "received"}
    db.add(ContactMessage(**body.model_dump(exclude={"website"})))
    db.commit()
    return {"status": "received"}


@router.get("/admin/messages")
def list_messages(_: CurrentAdmin, db: Db, page: int = Query(default=0, ge=0),
                  size: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
    rows = db.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc())
                      .offset(page * size).limit(size))
    return [{"id": m.id, "name": m.name, "email": m.email, "organisation": m.organisation,
             "topic": m.topic, "message": m.message, "created_at": m.created_at.isoformat()}
            for m in rows]


@router.delete("/admin/messages/{message_id}", status_code=204)
def delete_message(message_id: str, admin: CurrentAdmin, db: Db) -> None:
    row = db.get(ContactMessage, message_id)
    if row is None:
        raise HTTPException(404, "message not found")
    audit(db, admin.id, "contact_delete")
    db.delete(row)
    db.commit()


def _count(db: Db, model: Any, project_id: str, *extra: Any) -> int:
    return db.scalar(select(func.count()).select_from(model)
                     .where(model.project_id == project_id, *extra)) or 0


@router.get("/projects/{project_id}/overview")
def overview(project_id: str, user: CurrentUser, db: Db) -> dict[str, Any]:
    require(db, user, project_id, "viewer")
    names = db.scalar(select(func.count(func.distinct(DatasetVersion.name)))
                      .where(DatasetVersion.project_id == project_id)) or 0
    counts = {
        "datasets": names,
        "versions": _count(db, DatasetVersion, project_id),
        "derived": _count(db, DatasetVersion, project_id, DatasetVersion.parent_id.is_not(None)),
        "charts": _count(db, SavedChart, project_id),
        "pipelines": _count(db, SavedPipeline, project_id),
        "models": _count(db, MlModel, project_id),
        "schedules": _count(db, Schedule, project_id, Schedule.enabled),
        "connections": _count(db, Connection, project_id),
    }
    versions = db.scalars(select(DatasetVersion).where(DatasetVersion.project_id == project_id)
                          .order_by(DatasetVersion.created_at.desc()).limit(5))
    events = db.execute(
        select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.project_id == project_id)
        .order_by(AuditLog.created_at.desc()).limit(10))
    return {
        "counts": counts,
        "recent_versions": [{"id": v.id, "name": v.name, "number": v.number, "rows": v.rows,
                             "source": v.source, "created_at": v.created_at.isoformat()}
                            for v in versions],
        # Query text stays private to the person who wrote it.
        "activity": [{"action": e.action, "email": email, "created_at": e.created_at.isoformat(),
                      "detail": "" if e.action == "sql_query" else e.detail}
                     for e, email in events],
    }
