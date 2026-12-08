"""One retry rule for every AI call and web search.

Each call gets 1 attempt plus at most 2 retries. Only temporary failures are
retried: rate limits (429), server errors (5xx), timeouts and dropped
connections. A bad key, a missing model or a malformed request fails at once,
because asking again cannot fix it.
"""

from __future__ import annotations

import random
import time
from typing import Callable, TypeVar

import openai
import requests
from tavily import errors as tavily_errors

from app.logger import logger

T = TypeVar("T")

RETRIES = 2
BASE_DELAY = 1.0
MAX_DELAY = 20.0


def _status(exc: BaseException) -> int | None:
    code = getattr(exc, "status_code", None)
    if code is None:
        response = getattr(exc, "response", None)
        code = getattr(response, "status_code", None)
    return code if isinstance(code, int) else None


def is_rate_limit(exc: BaseException) -> bool:
    return isinstance(exc, openai.RateLimitError) or _status(exc) == 429


def is_retryable(exc: BaseException) -> bool:
    """True for failures that may pass on a second try."""
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError)):
        return True
    if isinstance(exc, (tavily_errors.UsageLimitExceededError, tavily_errors.TimeoutError)):
        return True
    if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
        return True
    code = _status(exc)
    return code is not None and (code == 429 or code >= 500)


def retry_after(exc: BaseException) -> float | None:
    """The wait the provider asked for, in seconds, if it said."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    value = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def delay_for(attempt: int, exc: BaseException) -> float:
    """About 1s then 3s, with jitter, or the provider's Retry-After when longer."""
    backoff = BASE_DELAY * (3 ** (attempt - 1)) + random.uniform(0, 0.5)
    asked = retry_after(exc)
    return min(MAX_DELAY, max(backoff, asked or 0.0))


def with_retries(
    fn: Callable[[], T],
    label: str,
    retries: int = RETRIES,
    sleep: Callable[[float], None] = time.sleep,
    retry_rate_limits: bool = True,
) -> T:
    """Runs `fn`, retrying temporary failures up to `retries` times.

    With retry_rate_limits=False a 429 is raised at once, for callers that have
    another key or model to hand over to (see app.core.model_health)."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - re-raised below unless retryable
            attempt += 1
            if attempt > retries or not is_retryable(exc) or (not retry_rate_limits and is_rate_limit(exc)):
                raise
            wait = delay_for(attempt, exc)
            logger.warning(f"[RETRY] {label} failed ({type(exc).__name__}: {str(exc)[:120]}); retry {attempt}/{retries} in {wait:.1f}s")
            sleep(wait)
