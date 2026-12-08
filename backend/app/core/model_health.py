"""Rate-limit cooldowns and free fallbacks for AI models.

When a model refuses a key with a rate limit (429) or out-of-credit (402) error,
after its retries, that model is "cooling down" for that key until the limit
resets. The reset time comes from the provider when it says (`Retry-After`, or
OpenRouter's `X-RateLimit-Reset`), and is otherwise 24 hours. While a model
cools down, every call for it goes straight to its free fallback. The original
is not tried again until the cooldown ends, so one rate limit does not cost a
failed call on every later request.

Cooldowns live in the database (system_state), so every server instance sees
them, with a short in-memory copy to avoid a query per call.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone

from app.core.retry import retry_after
from app.logger import logger

DEFAULT_COOLDOWN = 24 * 60 * 60
MIN_COOLDOWN = 60
LOCAL_TTL = 30.0

# Free OpenRouter models that handle our web-search tool (checked with a real
# call on 2026-12-08), tried in order after the engine's own fallbacks.
FREE_POOL = [
    "OR: nvidia/nemotron-3.5-super-vl:free",
    "OR: nvidia/nemotron-3-ultra-550b-a55b:free",
    "OR: recursive/flint-v1.1:free",
]
FALLBACKS = {
    "OR: google/gemini-2.5-flash-lite": ["OR: google/gemma-4-31b-it:free"],
}

_local: dict[str, tuple[float, float | None]] = {}


def fallbacks_for(model: str) -> list[str]:
    """Free models to use, in order, when `model` is cooling down. OpenRouter only."""
    if not model.upper().startswith("OR:") or model.endswith(":free"):
        return []
    chain = FALLBACKS.get(model, []) + FREE_POOL
    return list(dict.fromkeys(m for m in chain if m != model))


def _key(model: str, api_key: str) -> str:
    digest = hashlib.sha1(f"{model}|{api_key}".encode()).hexdigest()[:40]
    return f"cd:{digest}"


def is_limit_error(exc: BaseException) -> bool:
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code in (402, 429)


def reset_at(exc: BaseException, now: float | None = None) -> float:
    """When the limit behind `exc` lifts, as a Unix time."""
    now = now or time.time()
    candidates: list[float] = []
    wait = retry_after(exc)
    if wait:
        candidates.append(now + wait)
    body = getattr(exc, "body", None)
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except ValueError:
            body = None
    if isinstance(body, dict):
        err = body.get("error", body)
        headers = ((err or {}).get("metadata") or {}).get("headers") or {}
        raw = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
        try:
            value = float(raw)
            candidates.append(value / 1000 if value > 1e11 else value)
        except (TypeError, ValueError):
            pass
    future = [c for c in candidates if c > now]
    until = max(future) if future else now + DEFAULT_COOLDOWN
    return max(until, now + MIN_COOLDOWN)


def _session():
    from app.db import SessionLocal

    return SessionLocal() if SessionLocal else None


def cooling_until(model: str, api_key: str) -> float | None:
    """The time `model` may be tried again with `api_key`, or None if it is usable now."""
    key = _key(model, api_key)
    now = time.time()
    cached = _local.get(key)
    if cached and cached[0] > now:
        until = cached[1]
        return until if until and until > now else None
    until = None
    db = _session()
    if db is not None:
        try:
            from app import models

            row = db.get(models.SystemState, key)
            value = (row.value or {}) if row else {}
            until = float(value.get("until") or 0) or None
        except Exception as exc:  # a broken lookup must not stop answers
            logger.warning(f"[MODEL HEALTH] Could not read cooldown for {model}: {exc}")
        finally:
            db.close()
    _local[key] = (now + LOCAL_TTL, until)
    return until if until and until > now else None


def cool_down(model: str, api_key: str, until: float, reason: str) -> None:
    """Stops using `model` with `api_key` until `until`."""
    key = _key(model, api_key)
    _local[key] = (time.time() + LOCAL_TTL, until)
    stamp = datetime.fromtimestamp(until, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    logger.warning(f"[MODEL HEALTH] {model} is rate-limited; using free fallbacks until {stamp} ({reason[:120]})")
    db = _session()
    if db is None:
        return
    try:
        from app import models

        row = db.get(models.SystemState, key)
        value = {"model": model, "until": until, "reason": reason[:300], "since": time.time()}
        if row is None:
            db.add(models.SystemState(key=key, value=value))
        else:
            row.value = value
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(f"[MODEL HEALTH] Could not save cooldown for {model}: {exc}")
    finally:
        db.close()


def call_with_fallback(model: str, user_keys, call):
    """Runs `call(model_to_use, client, clean_model)` on `model`, or on its free
    fallbacks while `model` cools down. Returns (result, model_used).

    A rate limit (after retries) puts the model in cooldown and moves on to the
    next fallback in the same request.
    """
    from app.config import resolve_llm

    candidates = [model] + fallbacks_for(model)
    last_exc: BaseException | None = None
    for candidate in candidates:
        client, clean = resolve_llm(candidate, user_keys=user_keys)
        key = client.api_key or ""
        if cooling_until(candidate, key):
            continue
        try:
            return call(candidate, client, clean), candidate
        except Exception as exc:
            if not is_limit_error(exc):
                raise
            cool_down(candidate, key, reset_at(exc), str(exc))
            last_exc = exc
    if last_exc is not None:
        raise last_exc
    # Everything is cooling down: try the original anyway rather than fail without asking.
    client, clean = resolve_llm(model, user_keys=user_keys)
    return call(model, client, clean), model
