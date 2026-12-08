import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.db import get_db
from app import models, schemas
from app.auth import (
    ADMIN_USERNAME,
    ADMIN_PASSWORD,
    create_access_token,
    session_token,
    get_current_user,
    get_current_user_optional,
    get_password_hash,
    verify_password,
    UserContext,
)
from app import trial
from app.logger import logger
from app.core import email, ratelimit, secrets_box
from app.services import keystore

router = APIRouter(prefix="/auth", tags=["auth"])


RESET_TOKEN_MINUTES = 30


def _is_admin_row(user: models.User) -> bool:
    return user.role == "admin" and user.username == ADMIN_USERNAME


def user_payload(user: models.User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_admin": _is_admin_row(user),
        "avatar_url": user.avatar_url,
    }


def _admin_account(db: Session) -> models.User | None:
    """The administrator's account row, created on first login. The password stays in
    ADMIN_PASSWORD; the row exists so the admin has notifications, saved keys and
    schedules like everyone else. Its stored hash is random and never accepted."""
    user = db.query(models.User).filter(func.lower(models.User.username) == ADMIN_USERNAME.lower()).first()
    if user is not None:
        if user.role != "admin":
            # A regular account registered this name before it was reserved. Never promote it.
            logger.error("Account %r exists but isn't the administrator; admin login runs without an account row", ADMIN_USERNAME)
            return None
        return user
    address = os.environ.get("ADMIN_EMAIL", "").strip().lower() or f"{ADMIN_USERNAME}@admin.invalid"
    if db.query(models.User).filter(models.User.email == address).first():
        address = f"{ADMIN_USERNAME}+{secrets.token_hex(4)}@admin.invalid"
    user = models.User(
        username=ADMIN_USERNAME, email=address, role="admin", password_hash=get_password_hash(secrets.token_urlsafe(32))
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Created the administrator account row")
    return user


@router.post("/login")
def login(creds: schemas.LoginRequest, request: Request, db: Session = Depends(get_db)):
    ratelimit.check_login_allowed(request, creds.username)
    if (
        ADMIN_PASSWORD
        and creds.username == ADMIN_USERNAME
        and hmac.compare_digest(creds.password.encode(), ADMIN_PASSWORD.encode())
    ):
        ratelimit.record_login_success(request, creds.username)
        account = _admin_account(db)
        if account is None:
            token = create_access_token({"sub": ADMIN_USERNAME, "role": "admin"})
            return {"access_token": token, "token_type": "bearer", "user": {"username": ADMIN_USERNAME, "role": "admin", "is_admin": True}}
        return {"access_token": session_token(account), "token_type": "bearer", "user": user_payload(account)}
    user = db.query(models.User).filter(models.User.username == creds.username).first()
    # The admin row only signs in with ADMIN_PASSWORD (above).
    if not user or _is_admin_row(user) or not verify_password(creds.password, user.password_hash):
        logger.warning("Failed login attempt for username: %s", creds.username)
        ratelimit.record_login_failure(request, creds.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    ratelimit.record_login_success(request, creds.username)
    return {"access_token": session_token(user), "token_type": "bearer", "user": user_payload(user)}


@router.post("/register")
def register(body: schemas.RegisterRequest, request: Request, db: Session = Depends(get_db)):
    ratelimit.check_signup_allowed(request)
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address")
    if body.username.strip().lower() in {ADMIN_USERNAME.lower(), "demo"}:
        raise HTTPException(409, "That username is reserved")
    if db.query(models.User).filter(func.lower(models.User.username) == body.username.strip().lower()).first():
        raise HTTPException(409, "That username is already in use")
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(409, "An account already exists for that email")
    user = models.User(username=body.username.strip(), email=email, password_hash=get_password_hash(body.password), role="user")
    db.add(user)
    db.commit()
    db.refresh(user)
    ratelimit.record_signup(request)
    token = session_token(user)
    logger.info("Registered account: %s", user.username)
    return {"access_token": token, "token_type": "bearer", "user": user_payload(user)}


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/password-reset")
def password_reset(body: schemas.PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    """Emails a single-use reset link. Always answers the same way, so it can't be used
    to find out which addresses have accounts."""
    if not email.is_configured():
        raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Password reset isn't available yet.")
    ratelimit.check_reset_allowed(request)
    address = body.email.strip().lower()
    generic = {"message": "If an account uses that address, a reset link is on its way. It works for 30 minutes."}
    user = db.query(models.User).filter(models.User.email == address).first()
    if user is None or _is_admin_row(user) or not ratelimit.reset_email_allowed(address):
        return generic

    token = secrets.token_urlsafe(32)
    # Only the newest link works.
    db.query(models.PasswordResetToken).filter_by(user_id=user.id, used_at=None).update({"used_at": _utcnow()})
    db.add(models.PasswordResetToken(user_id=user.id, token_hash=_hash_token(token), expires_at=_utcnow() + timedelta(minutes=RESET_TOKEN_MINUTES)))
    db.commit()
    link = email.app_url(f"/reset-password?token={token}")
    email.send(
        user.email,
        "Reset your PromptPulse password",
        f"Someone asked to reset the password for {user.username}.\n\nOpen this link to choose a new one (it works for {RESET_TOKEN_MINUTES} minutes):\n{link}\n\nIf it wasn't you, ignore this email; your password stays the same.",
        email.layout(
            "Reset your password",
            [f"Someone asked to reset the password for {user.username}.", f"The link works for {RESET_TOKEN_MINUTES} minutes. If it wasn't you, ignore this email; your password stays the same."],
            ("Choose a new password", link),
        ),
    )
    return generic


@router.post("/password-reset/confirm")
def password_reset_confirm(body: schemas.PasswordResetConfirm, request: Request, db: Session = Depends(get_db)):
    ratelimit.check_reset_allowed(request)
    record = db.query(models.PasswordResetToken).filter_by(token_hash=_hash_token(body.token)).first()
    if record is None or record.used_at is not None or record.expires_at < _utcnow():
        raise HTTPException(400, "This reset link has expired or was already used. Ask for a new one.")
    user = db.get(models.User, record.user_id)
    if user is None:
        raise HTTPException(400, "This reset link has expired or was already used. Ask for a new one.")
    user.password_hash = get_password_hash(body.new_password)
    user.password_version = (user.password_version or 0) + 1  # signs out every other session
    record.used_at = _utcnow()
    db.commit()
    db.refresh(user)
    ratelimit.record_login_success(request, user.username)
    return {"access_token": session_token(user), "token_type": "bearer", "user": user_payload(user)}


# ── Saved provider keys ────────────────────────────────────────────────────────

@router.get("/keys")
def list_keys(db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    return {"storage_enabled": secrets_box.is_configured(), "keys": keystore.list_saved(db, user.user_id)}


@router.put("/keys/{provider}")
def save_key(provider: str, body: schemas.ApiKeySave, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    if not user.user_id:
        raise HTTPException(403, "This session can't save keys. Log in again.")
    return keystore.save(db, user.user_id, provider, body.key)


@router.delete("/keys/{provider}", status_code=204)
def delete_key(provider: str, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    if user.user_id:
        keystore.remove(db, user.user_id, provider)


@router.get("/me")
def get_profile(db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    if user.user_id:
        record = db.get(models.User, user.user_id)
        if not record:
            raise HTTPException(401, "Account no longer exists")
        payload = user_payload(record)
    else:
        payload = {"username": user.username, "role": user.role, "is_admin": user.is_admin, "email": None, "avatar_url": None}
    payload["is_admin"] = user.is_admin
    payload["trial"] = trial.usage(db, user)
    return payload


@router.patch("/me")
def update_profile(body: schemas.ProfileUpdate, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    if not user.user_id:
        raise HTTPException(403, "The administrator profile can't be edited here")
    record = db.get(models.User, user.user_id)
    if not record:
        raise HTTPException(404, "Account not found")
    address = body.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", address):
        raise HTTPException(422, "Enter a valid email address")
    if _is_admin_row(record):
        # The administrator's name is fixed by ADMIN_USERNAME.
        if body.username.strip() != record.username:
            raise HTTPException(409, "The administrator's username is set on the server")
    elif body.username.strip().lower() in {ADMIN_USERNAME.lower(), "demo"}:
        raise HTTPException(409, "That username is reserved")
    username_conflict = db.query(models.User).filter(func.lower(models.User.username) == body.username.strip().lower(), models.User.id != record.id).first()
    email_conflict = db.query(models.User).filter(models.User.email == address, models.User.id != record.id).first()
    if username_conflict:
        raise HTTPException(409, "That username is already in use")
    if email_conflict:
        raise HTTPException(409, "That email address is already in use")
    if "avatar_url" in body.model_fields_set:
        if body.avatar_url and not body.avatar_url.startswith(("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")):
            raise HTTPException(422, "Profile images must be JPEG, PNG or WebP data URLs")
        record.avatar_url = body.avatar_url
    record.username = body.username.strip()
    record.email = address
    db.commit()
    db.refresh(record)
    # Sessions carry the username, so a rename needs a fresh token.
    return {**user_payload(record), "access_token": session_token(record)}


@router.post("/change-password")
def change_password(body: schemas.PasswordChange, db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    record = db.get(models.User, user.user_id) if user.user_id else None
    if user.is_admin or (record and _is_admin_row(record)):
        raise HTTPException(403, "The administrator password is set on the server (ADMIN_PASSWORD)")
    if not record or not verify_password(body.current_password, record.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    record.password_hash = get_password_hash(body.new_password)
    record.password_version = (record.password_version or 0) + 1  # signs out other sessions
    db.commit()
    db.refresh(record)
    # A fresh session for this browser, so changing the password doesn't log you out here.
    return {"message": "Password changed successfully", "access_token": session_token(record)}


@router.get("/trial")
def get_trial_usage(db: Session = Depends(get_db), user: UserContext = Depends(get_current_user)):
    """Free-trial runs and prompt suggestions used and left for this account."""
    return trial.usage(db, user)
