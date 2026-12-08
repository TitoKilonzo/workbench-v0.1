"""Accounts and sessions."""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import COOKIE, CurrentUser, Db
from app.core import security
from app.core.config import get_settings
from app.core.ratelimit import limit
from app.db.models import User
from app.services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Credentials(BaseModel):
    email: str = Field(max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=200)


class UserOut(BaseModel):
    id: str
    email: str
    is_admin: bool


def _start(response: Response, user: User) -> UserOut:
    settings = get_settings()
    response.set_cookie(
        COOKIE, security.create_token(user.id), httponly=True, samesite="strict",
        secure=settings.cookie_secure, max_age=settings.token_hours * 3600)
    return UserOut(id=user.id, email=user.email, is_admin=user.is_admin)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response, db: Db) -> UserOut:
    limit(f"register:{_client_key(request)}", 20)
    if not get_settings().allow_registration:
        raise HTTPException(403, "registration is disabled")
    user = User(email=body.email.lower(), password_hash=security.hash_password(body.password))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "an account with this email already exists") from error
    audit(db, user.id, "register")
    db.commit()
    return _start(response, user)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Db) -> UserOut:
    # Keyed by account as well as address: behind a proxy all addresses look alike.
    limit(f"login:{body.email.lower()}", 10)
    limit(f"login-ip:{_client_key(request)}", 100)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    hashed = user.password_hash if user else security.DUMMY_HASH
    valid = security.verify_password(body.password, hashed)
    audit(db, user.id if user else None, "login" if valid and user else "login_failed")
    db.commit()
    if not (user and valid):
        raise HTTPException(401, "wrong email or password")
    return _start(response, user)


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email, is_admin=user.is_admin)
