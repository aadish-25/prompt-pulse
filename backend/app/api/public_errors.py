"""What a failed answer tells the person who ran it.

The stored error is the raw provider or library message ("Error code: 429 -
Rate limit exceeded: free-models-per-day ..."). The administrator sees it as
is; everyone else gets one plain sentence about what happened and what to do.
"""
from __future__ import annotations

from app import schemas

_RULES = [
    (("429", "402", "rate limit", "usage limit", "quota", "credits"),
     "This AI engine reached its usage limit for now. Try again later."),
    (("empty answer",),
     "The AI engine didn't send back an answer. Try running it again."),
    (("timeout", "timed out", "connection"),
     "The AI engine took too long to respond. Try running it again."),
    (("tavily", "search"),
     "Web search wasn't available for this answer. Try running it again."),
    (("deleted before",),
     "The prompt or project was deleted before this answer ran."),
    (("stopped before it finished",),
     "This run stopped before it finished. Start a new run to try again."),
]
GENERIC = "Something went wrong getting this answer. Try running it again."


def public_error(error: str | None, user=None) -> str | None:
    if not error or getattr(user, "is_admin", False):
        return error
    text = error.lower()
    for needles, message in _RULES:
        if any(n in text for n in needles):
            return message
    return GENERIC


def execution_out(execution, user) -> schemas.PromptExecutionOut:
    out = schemas.PromptExecutionOut.model_validate(execution)
    out.error = public_error(out.error, user)
    return out
