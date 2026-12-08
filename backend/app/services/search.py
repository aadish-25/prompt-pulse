import os
from pydantic import BaseModel
from tavily import TavilyClient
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


def search(query: str, max_results: int = 10, api_key: str | None = None, trial: bool = False) -> list[SearchResult]:
    with log_span("tavily_search", query=query):
        client = get_tavily_client(api_key=api_key, trial=trial)
        # "basic" costs 1 Tavily credit instead of 2; the trial runs on a small budget.
        raw_res = with_retries(
            lambda: client.search(query=query, max_results=max_results, search_depth="basic" if trial else "advanced", timeout=30),
            label=f"search {query[:40]!r}",
        )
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
