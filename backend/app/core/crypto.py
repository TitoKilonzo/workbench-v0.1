"""Encryption of stored credentials."""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class CryptoError(Exception):
    """The encryption key is missing, invalid or does not match."""


def _fernet() -> Fernet:
    key = get_settings().encryption_key
    if key is None or not key.get_secret_value():
        raise CryptoError("set WB_ENCRYPTION_KEY to use saved connections")
    try:
        return Fernet(key.get_secret_value())
    except ValueError as error:
        raise CryptoError("WB_ENCRYPTION_KEY is not a valid Fernet key") from error


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as error:
        raise CryptoError("stored password cannot be decrypted with this key") from error
