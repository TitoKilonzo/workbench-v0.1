"""Password hashing and session tokens."""

import datetime as dt

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()
# Verified against when the email is unknown, so timing does not reveal accounts.
DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except VerificationError:
        return False


def create_token(user_id: str) -> str:
    settings = get_settings()
    expires = dt.datetime.now(dt.UTC) + dt.timedelta(hours=settings.token_hours)
    return jwt.encode({"sub": user_id, "exp": expires},
                      settings.secret_key.get_secret_value(), algorithm="HS256")


def read_token(token: str) -> str | None:
    try:
        payload = jwt.decode(token, get_settings().secret_key.get_secret_value(),
                             algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.InvalidTokenError:
        return None
    return str(payload["sub"])
