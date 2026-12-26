"""Authenticated encryption for user-supplied provider credentials.

The encryption key is supplied only through a server-side environment
secret. There is deliberately no development/default key.
"""
import os

from cryptography.fernet import Fernet, InvalidToken


class SecretStoreUnavailable(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = os.getenv("BYOK_ENCRYPTION_KEY")
    if not key:
        raise SecretStoreUnavailable("BYOK is not configured on this server")
    try:
        return Fernet(key.encode("ascii"))
    except Exception as exc:
        raise SecretStoreUnavailable("BYOK encryption key is invalid") from exc


def encrypt_secret(value: str) -> str:
    if not value or not value.strip():
        raise ValueError("A non-empty secret is required")
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretStoreUnavailable("Stored provider credential cannot be decrypted") from exc
