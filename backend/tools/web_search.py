# DuckDuckGo search wrapper. Returns snippets only, no API key required.
# DDGS is synchronous so calls run in a thread pool.
import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
import structlog

logger = structlog.get_logger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ddg_search")


def _search_sync(query: str, max_results: int) -> list[dict]:
    try:
        from duckduckgo_search import DDGS
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                })
        return results
    except Exception as e:
        logger.warning("web_search_failed", query=query[:80], error=str(e))
        return []


async def search(query: str, max_results: int = 5) -> list[dict]:
    loop = asyncio.get_event_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(_executor, _search_sync, query, max_results),
            timeout=8.0,
        )
    except asyncio.TimeoutError:
        logger.warning("web_search_timeout", query=query[:80])
        return []


async def multi_search(queries: list[str], max_results: int = 4) -> list[dict]:
    tasks = [search(q, max_results) for q in queries]
    results_per_query = await asyncio.gather(*tasks, return_exceptions=True)

    seen_urls: set[str] = set()
    combined: list[dict] = []
    for results in results_per_query:
        if isinstance(results, list):
            for r in results:
                url = r.get("url", "")
                if url not in seen_urls:
                    seen_urls.add(url)
                    combined.append(r)
    return combined


def format_for_prompt(results: list[dict]) -> str:
    if not results:
        return "No web search results available."

    lines = ["Web search results (use these to ground your analysis with current data):"]
    for i, r in enumerate(results, 1):
        title = r.get("title", "Untitled")
        snippet = r.get("snippet", "")
        url = r.get("url", "")
        lines.append(f"\n[{i}] {title}")
        if snippet:
            lines.append(f"    {snippet[:300]}")
        if url:
            lines.append(f"    Source: {url}")

    return "\n".join(lines)
