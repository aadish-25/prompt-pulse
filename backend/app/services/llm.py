import os
import json
from contextvars import ContextVar
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib.parse import urlparse
from pydantic import BaseModel
import openai
from openai import OpenAI
from app.core.model_health import call_with_fallback, cooling_until
from app.core.retry import with_retries
from app.services.search import search
from app.trial import TrialNotConfigured, is_trial
from app.services.citations import extract_cited
from app.config import (
    MAX_SEARCH_STEPS,
    MODEL,
    FORCE_MIN_SEARCHES,
    MIN_SEARCHES,
    resolve_llm,
)
from app.logger import logger, log_span

MAX_STEPS = MAX_SEARCH_STEPS + 1

# How much of each search result the engine reads. The full text is still stored
# with the source; the engine only needs enough to answer and cite.
RESULTS_PER_SEARCH = 5
SNIPPET_CHARS = 700
# Searches that run at the same time for one answer, to stay under rate limits.
PARALLEL_SEARCHES = 3


# The model that answered each call made for the current answer, in order.
_fallbacks_used: ContextVar[list[str] | None] = ContextVar("fallbacks_used", default=None)


def _chat_completion_with_retry(user_keys: dict[str, str] | None = None, **kwargs):
    """One chat call with the shared retry rule, on the model asked for or, while
    that model is rate-limited, on its free fallback (see app.core.model_health)."""
    raw_model = kwargs.pop("model")
    kwargs.setdefault("max_tokens", 1500)

    def call(candidate, client, clean_model):
        # A 429 hands over to the next key or model at once instead of waiting it out.
        return with_retries(
            lambda: client.chat.completions.create(model=clean_model, **kwargs),
            label=f"chat {candidate}",
            retry_rate_limits=False,
        )

    response, used = call_with_fallback(raw_model, user_keys, call)
    if used != raw_model:
        logger.info(f"[LLM] {raw_model} is cooling down; answered by {used}")
    tracked = _fallbacks_used.get()
    if tracked is not None:
        tracked.append(used)
    return response


def _cooling(model: str, user_keys) -> bool:
    try:
        client, _ = resolve_llm(model, user_keys=user_keys)
    except Exception:
        return False
    return cooling_until(model, client.api_key or "") is not None


class _Message:
    """Stands in for a chat message when a provider returned the answer inside an error."""

    def __init__(self, content: str):
        self.content = content
        self.tool_calls = None


def _written_answer(exc: Exception) -> str | None:
    """Groq rejects a reply that should have searched but answered instead
    (`tool_use_failed`), yet sends the written answer along. Use it."""
    if not isinstance(exc, openai.BadRequestError):
        return None
    body = getattr(exc, "body", None) or {}
    err = body.get("error", body) if isinstance(body, dict) else {}
    if isinstance(err, dict) and err.get("code") == "tool_use_failed":
        text = (err.get("failed_generation") or "").strip()
        return text or None
    return None


def _replayable(tc) -> dict:
    """A tool call to send back in the conversation. Keeps provider extras such as
    Gemini's `extra_content.google.thought_signature`, which Gemini 3 requires."""
    call = {
        "id": tc.id,
        "type": "function",
        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
    }
    extra = getattr(tc, "model_extra", None) or {}
    if extra.get("extra_content"):
        call["extra_content"] = extra["extra_content"]
    return call


class LLMSource(BaseModel):
    title: str
    url: str
    content: str
    domain: str
    cited: bool = False
    raw_response: dict | None = None


class PromptResult(BaseModel):
    answer: str
    queries: list[str]
    sources: list[LLMSource]
    model: str
    forced_min_searches: bool
    # The free fallback that wrote the answer while `model` was rate-limited.
    answered_by: str | None = None


def build_system() -> str:
    return (
        f"Date: {date.today():%B %d, %Y}. You are a careful research assistant. "
        "Answer the user's question directly and use web search for current or externally verifiable facts. "
        "Do not invent sources, quotations, statistics, or citations. If the available evidence is incomplete, say so. "
        "Format the answer as clean Markdown: use concise headings when useful, short paragraphs, and lists for multiple items. "
        "After each factual claim supported by a search result, append its source reference in square brackets, e.g. [2]. "
        "Use only reference numbers that were actually supplied by the search tool. "
        "Ensure every factual claim is supported by inline bracket citations like [1] or [2]."
    )


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "search query"}
                },
                "required": ["query"],
            },
        },
    }
]


def get_domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def searches_itself(model: str) -> bool:
    """Engines that run their own web search and can't call ours (Perplexity)."""
    return "perplexity/" in (model or "").lower()


def _run_self_searching(prompt: str, model: str, user_keys) -> "PromptResult | None":
    """One call; the engine searches by itself and returns the pages it cited."""
    response = _chat_completion_with_retry(
        user_keys=user_keys,
        model=model,
        messages=[
            {"role": "system", "content": build_system().split(" After each factual claim")[0]},
            {"role": "user", "content": prompt},
        ],
    )
    tracked = _fallbacks_used.get()
    if tracked and tracked[-1] != model:
        # Perplexity was rate-limited and a fallback answered without searching.
        # Drop that answer; the caller runs the fallback with our web search instead.
        tracked.pop()
        return None
    message = response.choices[0].message
    answer = message.content or ""
    if not answer.strip():
        raise RuntimeError(f"{model} returned an empty answer")
    sources: list[LLMSource] = []
    seen: set[str] = set()
    for note in getattr(message, "annotations", None) or []:
        cite = note.get("url_citation") if isinstance(note, dict) else getattr(note, "url_citation", None)
        if cite is None:
            continue
        url = cite.get("url") if isinstance(cite, dict) else getattr(cite, "url", "")
        title = cite.get("title") if isinstance(cite, dict) else getattr(cite, "title", "")
        if not url or url in seen:
            continue
        seen.add(url)
        sources.append(LLMSource(title=title or url, url=url, content="", domain=get_domain(url), cited=True))
    logger.info(f"[PROMPT DONE] {model} searched by itself: {len(sources)} cited sources")
    return PromptResult(answer=answer, queries=[], sources=sources, model=model, forced_min_searches=False)


def run_prompt(
    prompt: str,
    model: str | None = None,
    user_keys: dict[str, str] | None = None,
) -> PromptResult:
    used: list[str] = []
    token = _fallbacks_used.set(used)
    try:
        result = _run_prompt(prompt, model, user_keys)
    finally:
        _fallbacks_used.reset(token)
    # The last call writes the answer, so its model is the one that answered.
    if used and used[-1] != result.model:
        result.answered_by = used[-1]
    return result


def _run_prompt(prompt: str, model: str | None, user_keys) -> PromptResult:
    with log_span("run_prompt", prompt=prompt[:60], model=model or MODEL):
        # Preserve the provider prefix (OR:, GROQ:, DS:) until the request is routed.
        # Stripping it here silently sent every model through the OpenRouter fallback.
        active_model = (model or MODEL).strip()
        queries: list[str] = []
        sources: list[LLMSource] = []
        number_of: dict[str, int] = {}
        messages = [
            {"role": "system", "content": build_system()},
            {"role": "user", "content": prompt},
        ]

        # While Perplexity is rate-limited its free fallback answers instead,
        # using our web search like the other engines.
        if searches_itself(active_model) and not _cooling(active_model, user_keys):
            result = _run_self_searching(prompt, active_model, user_keys)
            if result is not None:
                return result

        tavily_key = (user_keys or {}).get("tavily")

        trial = is_trial(user_keys)

        def fetch(query: str):
            return search(query, max_results=RESULTS_PER_SEARCH, api_key=tavily_key, trial=trial)

        def run_searches(tool_calls) -> list[dict]:
            """Runs the searches the engine asked for at the same time and
            returns one tool message per call, in the order it asked."""
            asked = []
            for tc in tool_calls:
                try:
                    q_text = (json.loads(tc.function.arguments or "{}").get("query") or "").strip()
                except json.JSONDecodeError:
                    q_text = ""
                asked.append((tc, q_text))
            wanted = [q for _, q in asked if q]
            with ThreadPoolExecutor(max_workers=max(1, min(PARALLEL_SEARCHES, len(wanted)))) as pool:
                found = dict(zip(wanted, pool.map(fetch, wanted))) if wanted else {}
            replies = []
            for tc, q_text in asked:
                lines = []
                if q_text:
                    queries.append(q_text)
                    for r in found.get(q_text, []):
                        url = r.url
                        if url not in number_of:
                            sources.append(
                                LLMSource(
                                    title=r.title,
                                    url=url,
                                    content=r.content,
                                    domain=get_domain(url),
                                    raw_response=r.raw_response,
                                )
                            )
                            number_of[url] = len(sources)
                        snippet = (r.content or "")[:SNIPPET_CHARS]
                        lines.append(f"[{number_of[url]}] {r.title}\nURL: {url}\n{snippet}")
                replies.append({"role": "tool", "tool_call_id": tc.id, "content": "\n\n".join(lines) or "No results."})
            return replies

        # 1. Plan: the engine asks for all its first searches at once.
        # 2. One optional follow-up round of searches.
        # 3. The final answer, from the sources gathered.
        plan_note = (
            f"Before answering, call web_search {MIN_SEARCHES} times at once, with {MIN_SEARCHES} different, "
            "specific queries that together cover the question."
        )
        messages[0]["content"] += " " + plan_note
        steps = ("required", "auto", "none")
        answer = ""
        for step, tool_choice in enumerate(steps):
            if tool_choice == "none":
                messages.append(
                    {
                        "role": "user",
                        "content": "Searching is finished. Write your final answer now, "
                        "using only the sources you already have.",
                    }
                )
            logger.info(f"[AGENT LOOP] Step {step + 1}/{len(steps)} | Tool choice: {tool_choice} | Queries so far: {len(queries)}")
            kwargs = {"model": active_model, "messages": messages}
            if tool_choice != "none":
                kwargs.update(tools=TOOLS, tool_choice=tool_choice)
            try:
                response = _chat_completion_with_retry(user_keys=user_keys, **kwargs)
                msg = response.choices[0].message
            except Exception as exc:
                written = _written_answer(exc)
                if written is None:
                    raise
                logger.warning("[AGENT LOOP] Engine answered without searching; using its answer")
                msg = _Message(written)

            if tool_choice == "none" or not msg.tool_calls:
                answer = msg.content or ""
                if answer.strip() or tool_choice == "none":
                    break
                # No searches and no text: ask once more for the written answer.
                logger.warning("[AGENT LOOP] Engine replied with nothing; asking for the final answer")
                continue

            messages.append(
                {
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [_replayable(tc) for tc in msg.tool_calls],
                }
            )
            messages.extend(run_searches(msg.tool_calls))

        if not answer.strip():
            raise RuntimeError(f"{active_model} returned an empty answer")
        cited = extract_cited(answer)
        for i, s in enumerate(sources, start=1):
            s.cited = i in cited

        logger.info(f"[PROMPT DONE] Extracted {len(sources)} sources, {sum(1 for s in sources if s.cited)} cited")
        return PromptResult(
            answer=answer,
            queries=queries,
            sources=sources,
            model=active_model,
            forced_min_searches=FORCE_MIN_SEARCHES,
        )
