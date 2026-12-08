import os
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
from pydantic import BaseModel
from fastapi import Depends, HTTPException, Security, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.db import get_db
from app import models
from app.logger import logger

# Configuration
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY") or secrets.token_urlsafe(48)
JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "10080"))  # 7 days

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
DEMO_USERNAME = "demo"

FREE_TIER_PROMPT_LIMIT = int(os.environ.get("FREE_TIER_PROMPT_LIMIT", "5"))

security_bearer = HTTPBearer(auto_error=False)


class TokenData(BaseModel):
    username: str
    role: str  # "admin" | "demo" | "user"
    exp: Optional[int] = None


class UserContext(BaseModel):
    username: str
    role: str
    is_admin: bool
    is_demo: bool
    user_id: int | None = None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password or not plain_password or not isinstance(hashed_password, str) or not isinstance(plain_password, str):
        return False
    try:
        scheme, rounds, salt, digest = hashed_password.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        calculated = hashlib.pbkdf2_hmac("sha256", plain_password.encode(), salt.encode(), int(rounds)).hex()
        return hmac.compare_digest(calculated, digest)
    except (ValueError, TypeError, AttributeError, OverflowError):
        return False


def get_password_hash(password: str) -> str:
    rounds = 310_000
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), rounds).hex()
    return f"pbkdf2_sha256${rounds}${salt}${digest}"


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> TokenData:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        username: str = payload.get("sub")
        role: str = payload.get("role", "demo")
        if username is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing subject identity",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return TokenData(username=username, role=role, exp=payload.get("exp"))
    except jwt.PyJWTError as e:
        # The library's message ("Signature verification failed", "Not enough segments")
        # tells an attacker how the token was checked; log it, return a plain message.
        logger.info(f"[AUTH] Rejected token: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired or is invalid. Log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def payload_user_id(token: str) -> int | None:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        value = payload.get("user_id")
        return int(value) if value is not None else None
    except (jwt.PyJWTError, TypeError, ValueError):
        return None


def get_current_user(
    auth_header: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
) -> UserContext:
    """Strict dependency for protected routes. Raises 401 if unauthenticated."""
    if not auth_header or not auth_header.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_data = decode_token(auth_header.credentials)
    is_admin = (token_data.username == ADMIN_USERNAME and token_data.role == "admin")
    return UserContext(
        username=token_data.username,
        role=token_data.role,
        is_admin=is_admin,
        is_demo=(token_data.role == "demo"),
        user_id=payload_user_id(auth_header.credentials),
    )


def get_current_user_optional(
    auth_header: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
) -> UserContext:
    """Returns authenticated user if bearer token is present, else demo guest context."""
    if not auth_header or not auth_header.credentials:
        # Default to demo context for frictionless onboarding
        return UserContext(
            username=DEMO_USERNAME,
            role="demo",
            is_admin=False,
            is_demo=True,
        )

    token_data = decode_token(auth_header.credentials)
    is_admin = (token_data.username == ADMIN_USERNAME and token_data.role == "admin")
    return UserContext(
        username=token_data.username,
        role=token_data.role,
        is_admin=is_admin,
        is_demo=(token_data.role == "demo"),
        user_id=payload_user_id(auth_header.credentials),
    )


def require_admin_user(
    current_user: UserContext = Depends(get_current_user_optional),
) -> UserContext:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this operation",
        )
    return current_user


def get_byok_keys_from_request(request: Request) -> dict[str, str]:
    """Extract user-provided API keys from HTTP headers."""
    raw_headers = getattr(request, "headers", {})
    headers_lower = {}
    if hasattr(raw_headers, "items"):
        headers_lower = {str(k).lower(): v for k, v in raw_headers.items()}
    elif hasattr(raw_headers, "get"):
        for header_name in ["x-openrouter-key", "x-groq-key", "x-deepseek-key", "x-tavily-key"]:
            val = raw_headers.get(header_name)
            if val is not None:
                headers_lower[header_name] = val

    keys = {}
    if openrouter := headers_lower.get("x-openrouter-key"):
        if isinstance(openrouter, str) and openrouter.strip():
            keys["openrouter"] = openrouter.strip()
    if groq := headers_lower.get("x-groq-key"):
        if isinstance(groq, str) and groq.strip():
            keys["groq"] = groq.strip()
    if deepseek := headers_lower.get("x-deepseek-key"):
        if isinstance(deepseek, str) and deepseek.strip():
            keys["deepseek"] = deepseek.strip()
    if tavily := headers_lower.get("x-tavily-key"):
        if isinstance(tavily, str) and tavily.strip():
            keys["tavily"] = tavily.strip()
    return keys


def _shared_demo_run_count(db: Session) -> int:
    """
    The demo account has no user row, so its allowance is shared across every ownerless
    (demo) project. Counting per project let anyone reset the quota by creating a project.
    """
    return (
        db.query(models.PromptExecution)
        .join(models.Prompt)
        .join(models.Project)
        .filter(models.Project.owner_id.is_(None))
        .count()
    )


def provider_for_model(model_name: str | None) -> str:
    """Returns the BYOK provider key name ('openrouter', 'groq', ...) a model id is billed to."""
    from app.config import MODEL, PROVIDER_CONFIG

    raw = (model_name or MODEL).strip()
    if ":" in raw:
        prefix = raw.split(":", 1)[0].strip().upper()
        cfg = PROVIDER_CONFIG.get(prefix)
        if cfg:
            return cfg["name"]
    # Unprefixed ids are routed to OpenRouter by resolve_llm.
    return "openrouter"


def byok_covers(model_names: list[str | None], user_keys: dict[str, str]) -> bool:
    """
    True only when the caller supplied a key for every provider these models bill to.

    A partial set of BYOK headers must not lift the free-tier quota: resolve_llm falls
    back to the server key for any provider the user did not cover, so the server pays.
    """
    if not user_keys or not model_names:
        return False
    return all(provider_for_model(m) in user_keys for m in model_names)


def ensure_models_allowed(model_names: list[str | None], byok_provided: bool) -> None:
    """Server-funded runs are limited to the curated model list; full-BYOK runs may use any model."""
    if byok_provided:
        return
    from app.config import MODEL, SUPPORTED_MODELS

    unsupported = sorted({(m or MODEL).strip() for m in model_names} - set(SUPPORTED_MODELS))
    if unsupported:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported model(s) for server-funded runs: {', '.join(unsupported)}. "
                "Add your own provider API key to use other models."
            ),
        )


def enforce_free_tier_prompt_quota(
    db: Session,
    project_id: int,
    user: UserContext,
    byok_provided: bool = False,
    prompt_count_requested: int = 1,
):
    """
    Guards server resources:
    1. Admin user -> UNLIMITED
    2. User brought their own API key (BYOK) -> UNLIMITED
    3. Demo/Free user without BYOK -> max FREE_TIER_PROMPT_LIMIT (5 prompts lifetime total)
    """
    if user.is_admin or byok_provided:
        return

    user_free_runs = 0
    if user.user_id:
        user_record = db.get(models.User, user.user_id)
        if user_record and isinstance(getattr(user_record, "free_runs_used", None), (int, float)):
            user_free_runs = int(user_record.free_runs_used)
        total_server_runs = (
            db.query(models.PromptExecution)
            .join(models.Prompt)
            .join(models.Project)
            .filter(models.Project.owner_id == user.user_id)
            .count()
        )
    else:
        total_server_runs = _shared_demo_run_count(db)

    effective_runs = max(user_free_runs, total_server_runs)
    if (effective_runs + prompt_count_requested) > FREE_TIER_PROMPT_LIMIT:
        logger.warning(
            f"Free tier limit exceeded for project {project_id}: currently {effective_runs} runs. "
            f"Requested {prompt_count_requested}. Limit: {FREE_TIER_PROMPT_LIMIT}"
        )
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "FREE_TIER_EXHAUSTED",
                "message": (
                    f"Free trial limit reached ({FREE_TIER_PROMPT_LIMIT} prompts total). "
                    "To continue tracking unlimited prompts, please provide your own API key in Settings (Bring Your Own Key)."
                ),
                "current_usage": effective_runs,
                "limit": FREE_TIER_PROMPT_LIMIT,
                "requires_byok": True,
            },
        )


def charge_untracked_llm_calls(
    db: Session,
    project_id: int,
    user: UserContext,
    byok_provided: bool,
    call_count: int,
) -> None:
    """
    Quota gate for endpoints that call LLMs without creating execution rows
    (model comparison, prompt generation). Registered users spend free runs; the shared
    demo account has no counter to spend from, so it must bring its own keys.
    """
    if user.is_admin or byok_provided:
        return
    if not user.user_id:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "BYOK_REQUIRED",
                "message": "The demo workspace needs your own provider API key for this feature. Add one under My Profile.",
                "requires_byok": True,
            },
        )
    enforce_free_tier_prompt_quota(db, project_id, user, byok_provided=False, prompt_count_requested=call_count)
    increment_free_tier_usage(db, user, call_count)


def increment_free_tier_usage(db: Session, user: UserContext, count: int = 1) -> None:
    """Increments the persistent free_runs_used counter on the user account."""
    if user and user.user_id:
        user_record = db.get(models.User, user.user_id)
        if user_record:
            user_record.free_runs_used = (user_record.free_runs_used or 0) + count
            db.commit()
