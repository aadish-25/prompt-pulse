import os
from pydantic import BaseModel
from tavily import TavilyClient
from tavily import errors as tavily_errors
from app.core.retry import with_retries
from app.logger import logger, log_span


class SearchResult(BaseModel):
    title: str
    url: str
    content: str
    raw_response: dict | None = None


def get_tavily_client(api_key: str | None = None, trial: bool = False) -> TavilyClient:
    """The user's key first; on the free trial only the trial key, never the main one."""
    from app.trial import TrialNotConfigured

    key = (api_key or "").strip()
    if not key and trial:
        key = os.environ.get("DEMO_TAVILY_API_KEY", "").strip()
        if not key:
            logger.error("[TAVILY] Free trial has no DEMO_TAVILY_API_KEY; refusing to use the main key")
            raise TrialNotConfigured("The free trial's web search isn't set up yet.")
    if not key:
        key = os.environ.get("TAVILY_API_KEY", "").strip()
    return TavilyClient(api_key=key)


def _server_keys() -> list[str]:
    """TAVILY_API_KEY, then the extra keys in TAVILY_API_KEYS (comma separated)."""
    from app.config import _split_keys

    first = os.environ.get("TAVILY_API_KEY", "").strip()
    return list(dict.fromkeys(k for k in [first] + _split_keys(os.environ.get("TAVILY_API_KEYS", "")) if k))


def _out_of_credits(exc: BaseException) -> bool:
    if isinstance(exc, tavily_errors.UsageLimitExceededError):
        return True
    return "usage limit" in str(exc).lower()


def _search_once(client: TavilyClient, query: str, max_results: int, trial: bool) -> dict:
    # "basic" costs 1 Tavily credit, "advanced" costs 2. Every search uses basic:
    # advanced used up all the free server keys in two days (Dec 2026).
    return with_retries(
        lambda: client.search(query=query, max_results=max_results, search_depth="basic", timeout=30),
        label=f"search {query[:40]!r}",
    )


def search(query: str, max_results: int = 10, api_key: str | None = None, trial: bool = False) -> list[SearchResult]:
    with log_span("tavily_search", query=query):
        own = bool((api_key or "").strip())
        if own or trial:
            raw_res = _search_once(get_tavily_client(api_key=api_key, trial=trial), query, max_results, trial)
        else:
            # Server searches: a key out of credits hands over to the next one.
            keys = _server_keys() or [""]
            for i, key in enumerate(keys):
                try:
                    raw_res = _search_once(TavilyClient(api_key=key), query, max_results, trial)
                    break
                except Exception as exc:
                    if not _out_of_credits(exc) or i == len(keys) - 1:
                        raise
                    logger.warning(f"[TAVILY] Key #{i + 1} is out of credits; using key #{i + 2}")
        results = raw_res.get("results", [])
        logger.info(f"[TAVILY] Query '{query}' yielded {len(results)} search results")
        return [
            SearchResult(
                title=r.get("title", ""),
                url=r.get("url", ""),
                content=r.get("content", ""),
                raw_response=r,
            )
            for r in results
        ]
