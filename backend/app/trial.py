"""
The free trial: who pays for an AI call.

Every account gets TRIAL_RUNS free tracking runs. One run tracks up to
TRIAL_PROMPTS_PER_RUN prompts on up to TRIAL_ENGINES_PER_RUN engines, once; a run
with fewer prompts still uses a whole run. Trial runs are paid by the dedicated
trial keys (DEMO_OPENROUTER_API_KEY, DEMO_GROQ_API_KEY, DEMO_TAVILY_API_KEY) and
never by the main server keys.

The limits disappear once the user supplies their own key for every engine in the
request and, for anything that searches the web, a Tavily key. The administrator
is never limited and uses the main server keys.
"""
import os

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app import models
from app.logger import logger


def _int_env(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


TRIAL_RUNS = _int_env("TRIAL_RUNS", 2)
TRIAL_PROMPTS_PER_RUN = _int_env("TRIAL_PROMPTS_PER_RUN", 5)
TRIAL_ENGINES_PER_RUN = _int_env("TRIAL_ENGINES_PER_RUN", 2)
TRIAL_PROMPT_SUGGESTIONS = _int_env("TRIAL_PROMPT_SUGGESTIONS", 3)

# Cheap models only: GPT-4o, Claude and Perplexity cost many times more per answer.
_DEFAULT_TRIAL_MODELS = [
    "OR: openai/gpt-4o-mini",
    "GM: gemini-2.5-flash",
    # Gemini through OpenRouter: the UI now uses the direct route, but projects may have it saved.
    "OR: google/gemini-2.5-flash",
    "OR: meta-llama/llama-3.3-70b-instruct",
    "GROQ: llama-3.3-70b-versatile",
    "GROQ: llama-3.1-8b-instant",
]
TRIAL_MODELS = [
    m.strip() for m in os.environ.get("TRIAL_MODELS", ",".join(_DEFAULT_TRIAL_MODELS)).split(",") if m.strip()
]


def available_trial_models() -> list[str]:
    from app.config import has_trial_key

    return [m for m in TRIAL_MODELS if has_trial_key(m)]


class Credentials(dict):
    """
    The caller's own provider keys ({"openrouter": ..., "tavily": ...}), plus whether the
    request runs on the free trial. It travels everywhere user_keys already goes, so
    resolve_llm() and search() can pick the trial keys without a new parameter on every
    function in between.
    """

    def __init__(self, keys: dict[str, str] | None = None, trial: bool = False):
        super().__init__(keys or {})
        self.trial = trial


class TrialNotConfigured(RuntimeError):
    """A trial call needs a trial key that isn't set. Never fall back to the main keys."""


def is_trial(keys) -> bool:
    return bool(getattr(keys, "trial", False))


def _covered(engines: list[str], keys: dict[str, str], needs_search: bool) -> bool:
    from app.auth import byok_covers

    if not byok_covers(engines, keys):
        return False
    return "tavily" in keys if needs_search else True


_PROVIDER_LABELS = {"openrouter": "OpenRouter", "groq": "Groq", "deepseek": "DeepSeek", "agentrouter": "AgentRouter", "gemini": "Gemini"}


def _provider_label(model: str) -> str:
    from app.auth import provider_for_model

    name = provider_for_model(model)
    return _PROVIDER_LABELS.get(name, name.title())


def _model_label(model: str) -> str:
    return model.split(":", 1)[-1].strip().split("/")[-1]


def _reserve(db: Session, user_id: int, column, limit: int) -> bool:
    """Atomically takes one unit of allowance; False when none is left."""
    result = db.execute(
        update(models.User)
        .where(models.User.id == user_id, column < limit)
        .values({column: column + 1})
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1


def _exhausted(message: str, used: int, limit: int, code: str = "TRIAL_EXHAUSTED") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_402_PAYMENT_REQUIRED,
        detail={
            "code": code,
            "message": message,
            "used": used,
            "limit": limit,
            "requires_byok": True,
        },
    )


def authorize_tracking(
    db: Session,
    user,
    keys: dict[str, str],
    *,
    engines: list[str],
    prompt_count: int,
    rounds: int = 1,
) -> Credentials:
    """
    Decides who pays for a tracking run (a cycle, a batch or a single prompt) and,
    on the trial, uses up one free run. Raises 402/422 with a readable message
    when the request isn't allowed.
    """
    if user.is_admin or _covered(engines, keys, needs_search=True):
        return Credentials(keys)

    if rounds != 1:
        raise HTTPException(422, "The free trial runs each prompt once. Add your own AI and Tavily keys to run more rounds.")
    if len(engines) > TRIAL_ENGINES_PER_RUN:
        raise HTTPException(
            422,
            f"The free trial runs up to {TRIAL_ENGINES_PER_RUN} engines at a time. "
            "Pick fewer engines, or add your own AI and Tavily keys.",
        )
    if prompt_count > TRIAL_PROMPTS_PER_RUN:
        raise HTTPException(
            422,
            f"The free trial tracks up to {TRIAL_PROMPTS_PER_RUN} prompts per run. "
            "Select fewer prompts, or add your own AI and Tavily keys.",
        )
    from app.auth import provider_for_model

    for engine in engines:
        if engine not in TRIAL_MODELS and provider_for_model(engine) not in keys:
            raise HTTPException(
                422,
                f"{_model_label(engine)} isn't part of the free trial. "
                f"Add your own {_provider_label(engine)} key in My Profile to use it.",
            )

    if not _reserve(db, user.user_id, models.User.trial_runs_used, TRIAL_RUNS):
        raise _exhausted(
            f"You've used your {TRIAL_RUNS} free runs. Add your own AI and Tavily keys in My Profile to keep tracking.",
            TRIAL_RUNS,
            TRIAL_RUNS,
        )
    logger.info(f"[TRIAL] User #{user.user_id} started a free run ({prompt_count} prompts x {len(engines)} engines)")
    return Credentials(keys, trial=True)


def authorize_suggestions(db: Session, user, keys: dict[str, str], model: str) -> Credentials:
    """Prompt suggestions: one AI call, no web search."""
    if user.is_admin or _covered([model], keys, needs_search=False):
        return Credentials(keys)
    from app.auth import provider_for_model

    if model not in TRIAL_MODELS:
        raise HTTPException(
            422,
            f"{_model_label(model)} isn't part of the free trial. "
            f"Add your own {_provider_label(model)} key in My Profile to use it.",
        )
    if not _reserve(db, user.user_id, models.User.trial_suggestions_used, TRIAL_PROMPT_SUGGESTIONS):
        raise _exhausted(
            f"You've used your {TRIAL_PROMPT_SUGGESTIONS} free prompt suggestions. Add your own AI key in My Profile for more.",
            TRIAL_PROMPT_SUGGESTIONS,
            TRIAL_PROMPT_SUGGESTIONS,
            code="TRIAL_SUGGESTIONS_EXHAUSTED",
        )
    return Credentials(keys, trial=True)


def authorize_own_keys_only(user, keys: dict[str, str], engines: list[str], feature: str) -> Credentials:
    """Features that aren't part of the trial at all, such as model comparison."""
    if user.is_admin or _covered(engines, keys, needs_search=False):
        return Credentials(keys)
    raise HTTPException(
        status_code=status.HTTP_402_PAYMENT_REQUIRED,
        detail={
            "code": "BYOK_REQUIRED",
            "message": f"{feature} isn't part of the free trial. Add your own OpenRouter key in My Profile to use it.",
            "requires_byok": True,
        },
    )


def _refund(db: Session, user_id: int | None, column) -> None:
    if not user_id:
        return
    db.execute(
        update(models.User)
        .where(models.User.id == user_id, column > 0)
        .values({column: column - 1})
        .execution_options(synchronize_session=False)
    )
    db.commit()
    logger.info(f"[TRIAL] Refunded one {column.key} to user #{user_id}")


def refund_run(db: Session, user_id: int | None) -> None:
    """Gives a free run back, e.g. when every answer in it failed."""
    _refund(db, user_id, models.User.trial_runs_used)


def refund_suggestion(db: Session, user_id: int | None) -> None:
    _refund(db, user_id, models.User.trial_suggestions_used)


def usage(db: Session, user) -> dict:
    """What the frontend shows about the trial."""
    runs_used = suggestions_used = 0
    if user.user_id:
        record = db.get(models.User, user.user_id)
        if record:
            runs_used = record.trial_runs_used or 0
            suggestions_used = record.trial_suggestions_used or 0
    return {
        "is_unlimited": bool(user.is_admin),
        "runs_used": runs_used,
        "runs_limit": TRIAL_RUNS,
        "runs_left": max(0, TRIAL_RUNS - runs_used),
        "prompts_per_run": TRIAL_PROMPTS_PER_RUN,
        "engines_per_run": TRIAL_ENGINES_PER_RUN,
        "suggestions_used": suggestions_used,
        "suggestions_limit": TRIAL_PROMPT_SUGGESTIONS,
        # Only engines the trial has a key for, so nobody is offered one that can't run.
        "trial_models": available_trial_models(),
    }
