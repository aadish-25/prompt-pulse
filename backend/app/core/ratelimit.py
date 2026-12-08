"""
Fixed-window rate limiting for login and sign-up.

Counters live in Redis when REDIS_URL is configured, so every serverless instance
shares them; otherwise they are kept in process memory (fine for a single server,
best-effort on Vercel, where each instance has its own memory).
"""
import os
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.cache import app_cache
from app.logger import logger

# Read at call time so deployments (and tests) can tune them through the environment.
def _limit(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


LOGIN_WINDOW_SECONDS = 15 * 60
SIGNUP_WINDOW_SECONDS = 24 * 60 * 60

_lock = threading.Lock()
_memory: dict[str, tuple[int, float]] = {}


def client_ip(request: Request) -> str:
    """
    The caller's IP. Behind Vercel's proxy the socket address is the proxy, and Vercel
    sets X-Forwarded-For itself; elsewhere that header is client-controlled, so it is
    only trusted when running on Vercel (or when TRUST_PROXY_HEADERS=1).
    """
    if os.environ.get("VERCEL") or os.environ.get("TRUST_PROXY_HEADERS") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _redis():
    return getattr(app_cache, "_client", None)


def count(key: str) -> tuple[int, int]:
    """Current (hits, seconds until the window resets) for a key, without adding a hit."""
    key = f"rl:{key}"
    client = _redis()
    if client is not None:
        try:
            value = client.get(key)
            ttl = client.ttl(key)
            return (int(value) if value else 0, max(int(ttl or 0), 0))
        except Exception as exc:  # fall through to memory
            logger.warning(f"[RATELIMIT] Redis read failed ({exc}); using memory counter")
    with _lock:
        hits, expires_at = _memory.get(key, (0, 0.0))
        now = time.time()
        if expires_at <= now:
            return 0, 0
        return hits, int(expires_at - now) + 1


def hit(key: str, window_seconds: int) -> int:
    """Adds one hit to a key's current window and returns the new count."""
    key = f"rl:{key}"
    client = _redis()
    if client is not None:
        try:
            hits = int(client.incr(key))
            if hits == 1 or client.ttl(key) < 0:
                client.expire(key, window_seconds)
            return hits
        except Exception as exc:
            logger.warning(f"[RATELIMIT] Redis write failed ({exc}); using memory counter")
    with _lock:
        now = time.time()
        hits, expires_at = _memory.get(key, (0, 0.0))
        if expires_at <= now:
            hits, expires_at = 0, now + window_seconds
        hits += 1
        _memory[key] = (hits, expires_at)
        return hits


def clear(key: str) -> None:
    key = f"rl:{key}"
    client = _redis()
    if client is not None:
        try:
            client.delete(key)
        except Exception:
            pass
    with _lock:
        _memory.pop(key, None)


def reset_all() -> None:
    """Test helper: forget every in-memory counter."""
    with _lock:
        _memory.clear()


def _too_many(seconds_left: int, what: str) -> HTTPException:
    minutes = max(1, -(-seconds_left // 60))
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many {what}. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
        headers={"Retry-After": str(max(seconds_left, 1))},
    )


def _login_keys(request: Request, username: str) -> tuple[str, str]:
    ip = client_ip(request)
    return f"login:{ip}:{username.strip().lower()}", f"login-ip:{ip}"


def check_login_allowed(request: Request, username: str) -> None:
    """Raises 429 when this username+IP, or this IP overall, has too many recent failures."""
    pair_key, ip_key = _login_keys(request, username)
    for key, limit in (
        (pair_key, _limit("LOGIN_MAX_FAILURES", 5)),
        (ip_key, _limit("LOGIN_MAX_FAILURES_PER_IP", 30)),
    ):
        hits, seconds_left = count(key)
        if hits >= limit:
            raise _too_many(seconds_left or LOGIN_WINDOW_SECONDS, "failed login attempts")


def record_login_failure(request: Request, username: str) -> None:
    pair_key, ip_key = _login_keys(request, username)
    hit(pair_key, LOGIN_WINDOW_SECONDS)
    hit(ip_key, LOGIN_WINDOW_SECONDS)


def record_login_success(request: Request, username: str) -> None:
    pair_key, _ = _login_keys(request, username)
    clear(pair_key)


def check_signup_allowed(request: Request) -> None:
    key = f"signup:{client_ip(request)}"
    hits, seconds_left = count(key)
    if hits >= _limit("SIGNUPS_PER_IP_PER_DAY", 3):
        raise _too_many(seconds_left or SIGNUP_WINDOW_SECONDS, "new accounts from this network today")


def record_signup(request: Request) -> None:
    hit(f"signup:{client_ip(request)}", SIGNUP_WINDOW_SECONDS)


RESET_WINDOW_SECONDS = 60 * 60


def check_reset_allowed(request: Request) -> None:
    """Password-reset requests and confirmations: a few per network per hour."""
    key = f"reset-ip:{client_ip(request)}"
    if hit(key, RESET_WINDOW_SECONDS) > _limit("PASSWORD_RESETS_PER_IP_PER_HOUR", 10):
        raise _too_many(count(key)[1] or RESET_WINDOW_SECONDS, "password reset attempts")


def reset_email_allowed(address: str) -> bool:
    """At most 3 reset emails per address per hour. Over the limit we silently send
    nothing, so the reply doesn't reveal whether the address has an account."""
    return hit(f"reset-mail:{address}", RESET_WINDOW_SECONDS) <= 3
