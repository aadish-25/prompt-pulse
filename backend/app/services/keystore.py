"""
Users' own provider keys. Saved keys are encrypted at rest (core/secrets_box) and
are what scheduled runs use; keys sent as X-*-Key headers still work and win over
saved ones for that request.
"""
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app import models
from app.auth import UserContext, get_byok_keys_from_request
from app.core import secrets_box
from app.logger import logger

# Provider names match the keys resolve_llm() and search() look up.
PROVIDERS = ("openrouter", "groq", "gemini", "deepseek", "tavily")
AI_PROVIDERS = tuple(p for p in PROVIDERS if p != "tavily")


def _check_provider(provider: str) -> str:
    provider = provider.strip().lower()
    if provider not in PROVIDERS:
        raise HTTPException(404, "Unknown provider")
    return provider


def list_saved(db: Session, user_id: int | None) -> list[dict]:
    if not user_id:
        return []
    rows = db.query(models.UserApiKey).filter_by(user_id=user_id).order_by(models.UserApiKey.provider).all()
    return [{"provider": r.provider, "last4": r.last4, "updated_at": r.updated_at} for r in rows]


def save(db: Session, user_id: int, provider: str, key: str) -> dict:
    provider = _check_provider(provider)
    key = (key or "").strip()
    if not key or len(key) > 400 or any(c.isspace() for c in key):
        raise HTTPException(422, "That doesn't look like an API key")
    if not secrets_box.is_configured():
        raise HTTPException(503, "Saving keys isn't set up on this server yet.")
    row = db.query(models.UserApiKey).filter_by(user_id=user_id, provider=provider).first()
    if row is None:
        row = models.UserApiKey(user_id=user_id, provider=provider)
        db.add(row)
    row.ciphertext = secrets_box.encrypt(key)
    row.last4 = key[-4:]
    db.commit()
    db.refresh(row)
    return {"provider": row.provider, "last4": row.last4, "updated_at": row.updated_at}


def remove(db: Session, user_id: int, provider: str) -> None:
    provider = _check_provider(provider)
    db.query(models.UserApiKey).filter_by(user_id=user_id, provider=provider).delete()
    db.commit()


def saved_keys(db: Session, user_id: int | None) -> dict[str, str]:
    """Decrypted saved keys. A key that can't be decrypted (secret changed) is skipped."""
    if not user_id:
        return {}
    keys = {}
    for row in db.query(models.UserApiKey).filter_by(user_id=user_id).all():
        plain = secrets_box.decrypt(row.ciphertext)
        if plain:
            keys[row.provider] = plain
        else:
            logger.warning(f"[KEYS] Saved {row.provider} key for user #{user_id} can't be decrypted; ignoring it")
    return keys


def keys_for(request: Request, db: Session, user: UserContext) -> dict[str, str]:
    """The keys a request runs with: saved keys, overridden by any sent as headers."""
    return {**saved_keys(db, user.user_id), **get_byok_keys_from_request(request)}
