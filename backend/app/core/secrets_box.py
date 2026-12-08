"""
Symmetric encryption for secrets we must keep: users' saved provider keys, and
keys carried inside queued tasks. Uses Fernet (AES-128-CBC + HMAC-SHA256).

The key comes from ENCRYPTION_SECRET. Keep it separate from JWT_SECRET_KEY so a
JWT rotation doesn't make saved keys unreadable. Without it, saving keys is off.
"""
import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken


class SecretsUnavailable(RuntimeError):
    """ENCRYPTION_SECRET isn't set, so secrets can't be stored or sealed."""


def _fernet() -> Fernet | None:
    secret = os.environ.get("ENCRYPTION_SECRET", "").strip()
    if not secret:
        return None
    # Any string works: derive a 32-byte key from it.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def is_configured() -> bool:
    return _fernet() is not None


def encrypt(plaintext: str) -> str:
    f = _fernet()
    if f is None:
        raise SecretsUnavailable("ENCRYPTION_SECRET is not set")
    return f.encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str | None:
    """Returns None when the value can't be read (wrong secret, tampered)."""
    f = _fernet()
    if f is None:
        return None
    try:
        return f.decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None
