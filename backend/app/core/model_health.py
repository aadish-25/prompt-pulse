"""Rate-limit cooldowns and free fallbacks for AI models.

When a model refuses a key with a rate limit (429) or out-of-credit (402) error,
after its retries, that model is "cooling down" for that key until the limit
resets. The reset time comes from the provider when it says (`Retry-After`,
OpenRouter's `X-RateLimit-Reset`, or Gemini's quota details: retryDelay for a
per-minute limit, midnight Pacific for a per-day one), and is otherwise 24 hours. While a model
cools down, every call for it goes straight to its free fallback. The original
is not tried again until the cooldown ends, so one rate limit does not cost a
failed call on every later request.

Cooldowns live in the database (system_state), so every server instance sees
them, with a short in-memory copy to avoid a query per call.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from app.core.retry import retry_after
from app.logger import logger

DEFAULT_COOLDOWN = 24 * 60 * 60
# A limit at the model's own provider, passed on by OpenRouter ("Provider returned
# error"), not our key's allowance. It usually lifts within minutes.
UPSTREAM_COOLDOWN = 5 * 60
MIN_COOLDOWN = 60
# Gemini's free daily allowance resets at midnight Pacific time.
try:
    from zoneinfo import ZoneInfo

    GEMINI_DAY_TZ = ZoneInfo("America/Los_Angeles")
except Exception:  # no tz database: Pacific standard time is close enough
    GEMINI_DAY_TZ = timezone(timedelta(hours=-8))
_RETRY_IN = re.compile(r"retry in ([0-9.]+)\s*s", re.I)
LOCAL_TTL = 30.0

# Free models that handle our web-search tool (each ran the full search-then-answer
# loop with real calls on 2026-12-09), tried in order after the engine's own fallbacks.
# Gemini comes last, on Google's keys, so a spent OpenRouter allowance still gets an answer.
FREE_POOL = [
    "OR: meta/muse-ember-1.1:free",
    "OR: liquid/lfm-3-1.7b:free",
    "GM: gemini-flash-lite-latest",
]
FALLBACKS: dict[str, list[str]] = {}

_local: dict[str, tuple[float, float | None]] = {}


# Engines a backup must not be, set per answer by excluding(): the other engines
# in the same tracking cycle. Otherwise a rate-limited ChatGPT could be answered by
# Perplexity's own model, and the two engines would be the same model in one run.
_excluded: ContextVar[frozenset[str]] = ContextVar("excluded_fallbacks", default=frozenset())


@contextmanager
def excluding(engines):
    """Within this block, fallbacks_for() never returns any of `engines`."""
    from app.config import current_model

    token = _excluded.set(frozenset(current_model(e) for e in engines if e))
    try:
        yield
    finally:
        _excluded.reset(token)


def fallbacks_for(model: str) -> list[str]:
    """Free models to use, in order, while `model` is rate-limited on every key.
    For OpenRouter and Gemini models, and for tracked engines on other providers
    (ChatGPT runs on Groq), so a spent Groq allowance still gets an answer."""
    from app.config import SUPPORTED_MODELS

    if model.split(":", 1)[0].strip().upper() not in ("OR", "GM") and model not in SUPPORTED_MODELS:
        return []
    chain = FALLBACKS.get(model, []) + FREE_POOL
    excluded = _excluded.get()
    return list(dict.fromkeys(m for m in chain if m != model and m not in excluded))


def _keys_for(candidate: str, client, user_keys) -> list[str]:
    """The key resolve_llm chose, then the rest of the server pool. A user's own
    key is used alone: their requests never spend our keys."""
    from app.config import server_key_pool

    first = client.api_key or ""
    if first in set((user_keys or {}).values()) or not hasattr(client, "with_options"):
        return [first]
    return list(dict.fromkeys([first] + server_key_pool(candidate)))


def _key(model: str, api_key: str) -> str:
    digest = hashlib.sha1(f"{model}|{api_key}".encode()).hexdigest()[:40]
    return f"cd:{digest}"


def is_limit_error(exc: BaseException) -> bool:
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code in (402, 429)


def is_dead_key_error(exc: BaseException) -> bool:
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code in (401, 403)


def is_provider_glitch(exc: BaseException) -> bool:
    """OpenRouter's "Provider returned error" 400: the model's host failed the call,
    not our request being wrong. Asking again, or another model, can answer it."""
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code == 400 and "provider returned error" in str(exc).lower()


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
    gemini = _gemini_reset(body, now)
    if gemini:
        candidates.append(gemini)
    upstream = False
    if isinstance(body, dict):
        err = body.get("error", body)
        metadata = (err or {}).get("metadata") or {}
        upstream = bool(metadata.get("provider_name") or metadata.get("raw"))
        headers = metadata.get("headers") or {}
        raw = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
        try:
            value = float(raw)
            candidates.append(value / 1000 if value > 1e11 else value)
        except (TypeError, ValueError):
            pass
    future = [c for c in candidates if c > now]
    until = max(future) if future else now + (UPSTREAM_COOLDOWN if upstream else DEFAULT_COOLDOWN)
    return max(until, now + MIN_COOLDOWN)


def _next_pacific_midnight(now: float) -> float:
    local = datetime.fromtimestamp(now, tz=GEMINI_DAY_TZ)
    midnight = datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tzinfo=GEMINI_DAY_TZ)
    return midnight.timestamp()


def _gemini_reset(body, now: float) -> float | None:
    """When a Gemini limit lifts. Google sends no Retry-After header: the body
    names the quota (per minute or per day) and a retryDelay such as "37s".
    Its OpenAI-compatible endpoint wraps the error in a list."""
    if isinstance(body, list) and body:
        body = body[0]
    if not isinstance(body, dict):
        return None
    err = body.get("error", body)
    if not isinstance(err, dict):
        err = body
    details = err.get("details") if isinstance(err.get("details"), list) else []
    text = json.dumps(err)
    if "PerDay" in text:
        return _next_pacific_midnight(now)
    for item in details:
        delay = str(item.get("retryDelay") or "") if isinstance(item, dict) else ""
        if delay.endswith("s"):
            try:
                return now + float(delay[:-1])
            except ValueError:
                pass
    match = _RETRY_IN.search(str(err.get("message") or ""))
    if match:
        return now + float(match.group(1))
    if "PerMinute" in text:
        return now + MIN_COOLDOWN
    return None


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
    next fallback in the same request. A "Provider returned error" 400 is asked
    once more, then hands over to the next fallback without a cooldown.
    """
    from app.config import resolve_llm

    candidates = [model] + fallbacks_for(model)
    last_exc: BaseException | None = None
    for candidate in candidates:
        client, clean = resolve_llm(candidate, user_keys=user_keys)
        for key in _keys_for(candidate, client, user_keys):
            if cooling_until(candidate, key):
                continue
            keyed = client if key == client.api_key else client.with_options(api_key=key)
            try:
                try:
                    return call(candidate, keyed, clean), candidate
                except Exception as exc:
                    if not is_provider_glitch(exc):
                        raise
                    # The model's host failed once: ask it again before moving on.
                    logger.warning(f"[MODEL HEALTH] {candidate}: provider error; asking it once more")
                    return call(candidate, keyed, clean), candidate
            except Exception as exc:
                if is_provider_glitch(exc):
                    # Failed twice at the model's host: the key is fine, so skip
                    # this model's other keys and hand over to the next fallback.
                    logger.warning(f"[MODEL HEALTH] {candidate}: provider error again; trying the next model")
                    last_exc = exc
                    break
                own_key = key in set((user_keys or {}).values())
                if is_dead_key_error(exc) and not own_key:
                    # A revoked or unpaid server key: set it aside and use the next one.
                    cool_down(candidate, key, time.time() + DEFAULT_COOLDOWN, str(exc))
                    last_exc = exc
                    continue
                if not is_limit_error(exc):
                    raise
                cool_down(candidate, key, reset_at(exc), str(exc))
                last_exc = exc
    if last_exc is not None:
        raise last_exc
    # Everything is cooling down: try the original anyway rather than fail without asking.
    client, clean = resolve_llm(model, user_keys=user_keys)
    return call(model, client, clean), model
