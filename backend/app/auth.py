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

security_bearer = HTTPBearer(auto_error=False)


class TokenData(BaseModel):
    username: str
    role: str  # "admin" | "user"
    exp: Optional[int] = None


class UserContext(BaseModel):
    username: str
    role: str
    is_admin: bool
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
        role: str = payload.get("role", "")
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


def _user_from_token(token: str, db: Session | None = None) -> UserContext:
    token_data = decode_token(token)
    is_admin = token_data.username == ADMIN_USERNAME and token_data.role == "admin"
    user_id = payload_user_id(token)
    # Only the administrator and registered accounts exist. Tokens from the removed
    # shared demo account (or any token without an account id) are rejected.
    if not is_admin and (token_data.role == "demo" or not user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired or is invalid. Log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user_id and db is not None:
        # The account must still exist, and a password change ends older sessions.
        record = db.get(models.User, user_id)
        try:
            version = int(jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM]).get("pwv", 0))
        except (jwt.PyJWTError, TypeError, ValueError):
            version = -1
        # The name must match too: a token minted against another database (same secret,
        # different rows) must not act as whoever has that id here.
        if record is None or record.username != token_data.username or version != (record.password_version or 0):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Your session has expired or is invalid. Log in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    return UserContext(username=token_data.username, role=token_data.role, is_admin=is_admin, user_id=user_id)


def session_token(user) -> str:
    """A session for a database user row."""
    return create_access_token(
        {"sub": user.username, "role": user.role, "user_id": user.id, "pwv": user.password_version or 0}
    )


def get_current_user(
    auth_header: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    db: Session = Depends(get_db),
) -> UserContext:
    """Dependency for every account route. Raises 401 if there is no valid session."""
    if not auth_header or not auth_header.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _user_from_token(auth_header.credentials, db)


# Requests without a session used to fall back to a shared "demo" account that anyone
# could edit. That account is gone, so the "optional" dependency now requires a login;
# the name stays so the routes that use it read the same.
get_current_user_optional = get_current_user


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
        for header_name in ["x-openrouter-key", "x-groq-key", "x-deepseek-key", "x-gemini-key", "x-tavily-key"]:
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
    if gemini := headers_lower.get("x-gemini-key"):
        if isinstance(gemini, str) and gemini.strip():
            keys["gemini"] = gemini.strip()
    if tavily := headers_lower.get("x-tavily-key"):
        if isinstance(tavily, str) and tavily.strip():
            keys["tavily"] = tavily.strip()
    return keys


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
