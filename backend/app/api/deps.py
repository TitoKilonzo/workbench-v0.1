"""Authentication and project role checks."""

from typing import Annotated, Literal

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.ratelimit import limit
from app.core.security import read_token
from app.db.models import DatasetVersion, Membership, User
from app.db.session import get_session

Role = Literal["viewer", "editor", "owner"]
_RANK: dict[str, int] = {"viewer": 1, "editor": 2, "owner": 3}
COOKIE = "wb_session"

Db = Annotated[Session, Depends(get_session)]


def current_user(db: Db, wb_session: Annotated[str | None, Cookie()] = None) -> User:
    user_id = read_token(wb_session) if wb_session else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "sign in to continue")
    limit(f"user:{user.id}", 300)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(403, "this action needs an administrator account")
    return user


CurrentAdmin = Annotated[User, Depends(current_admin)]


def require(db: Session, user: User, project_id: str, role: Role) -> None:
    membership = db.get(Membership, (project_id, user.id))
    if membership is None:
        raise HTTPException(404, "project not found")  # do not reveal existence
    if _RANK[membership.role] < _RANK[role]:
        raise HTTPException(403, f"this action needs the {role} role")


def version_for(db: Session, user: User, version_id: str, role: Role) -> DatasetVersion:
    version = db.get(DatasetVersion, version_id)
    if version is None:
        raise HTTPException(404, "dataset version not found")
    require(db, user, version.project_id, role)
    return version
