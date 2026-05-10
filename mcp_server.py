"""FastMCP server exposing sweepstakes casino market intelligence.

Run as:
    python mcp_server.py --transport stdio   # local (Claude Desktop, Claude Code)
    python mcp_server.py --transport http    # remote (Modal, public URL)
"""

from __future__ import annotations

import argparse
import json
import os

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.streamable_http import TransportSecuritySettings
from tavily import TavilyClient

from cache import Cache
from sources import (
    DIRECTORY_SOURCES,
    SourceError,
    TavilyClientProtocol,
    get_all_directory_casinos,
    get_recent_news_items,
)

# Load .env at import time so both stdio and HTTP entry points see env vars
# without each having to remember to call load_dotenv().
load_dotenv()

# Kept exported so existing tests that pre-seed the cache for one source
# continue to work; the live tool now aggregates across DIRECTORY_SOURCES.
LSR_URL = DIRECTORY_SOURCES["legalsportsreport"]
DEFAULT_DB_PATH = "cache.db"


async def _list_casinos_handler(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    state: str | None,
) -> str:
    """Return the merged + deduped casino list across all 5 directory sources."""
    try:
        casinos, meta = await get_all_directory_casinos(
            cache=cache, tavily_client=tavily
        )
    except SourceError as exc:
        return json.dumps(
            {"error": f"All directory sources unavailable: {exc}"}
        )

    if state:
        wanted = state.strip().upper()
        # Include casinos with unknown state availability — directory parsing
        # currently doesn't extract per-casino states, so filtering them out
        # would hide most results.
        casinos = [c for c in casinos if not c.states or wanted in c.states]

    return json.dumps(
        {
            "casinos": [c.to_dict() for c in casinos],
            "count": len(casinos),
            "sources_succeeded": meta["sources_succeeded"],
            "sources_total": meta["sources_total"],
            "sources_failed": meta["sources_failed"],
            "warning": meta["warning"],
        }
    )


async def _recent_news_handler(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    query: str,
    days_back: int,
) -> str:
    """Return news items for ``query`` over the past ``days_back`` days."""
    # Always scope queries to the sweepstakes domain so callers don't have to.
    scoped_query = query if "sweepstakes" in query.lower() else f"{query} sweepstakes casino"

    try:
        items, meta = await get_recent_news_items(
            cache=cache,
            tavily_client=tavily,
            query=scoped_query,
            days_back=days_back,
        )
    except SourceError as exc:
        return json.dumps(
            {"error": f"Search unavailable and no cached data: {exc}"}
        )

    return json.dumps(
        {
            "items": [i.to_dict() for i in items],
            "count": len(items),
            "from_cache": meta["from_cache"],
            "warning": meta["warning"],
        }
    )


def build_app(*, cache: Cache, tavily: TavilyClientProtocol) -> FastMCP:
    # DNS rebinding protection guards local MCP servers against malicious
    # websites pivoting through a user's browser. This server is public, has
    # no auth, and exposes only public market data — the protection blocks
    # legitimate clients while protecting nothing of value here.
    mcp = FastMCP(
        "MktIntelMCP",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
        # Each request is self-contained: no server-side session state.
        # Required for serverless deployments where containers scale to zero
        # and consecutive requests may land on different instances.
        stateless_http=True,
    )

    @mcp.tool()
    async def list_sweeps_casinos(state: str | None = None) -> str:
        """List currently active US sweepstakes casinos.

        Use this to discover what sweepstakes casinos are operating in the US
        and (when supplied) which operate in a given state. Returns a JSON
        object with casinos, a count, and freshness metadata.

        Args:
            state: Optional 2-letter US state code (e.g. "TX", "FL"). When
                provided, casinos known to operate there are returned.
                Casinos with unknown state coverage are also included so
                callers don't see an empty result while state data is sparse.
        """
        return await _list_casinos_handler(cache=cache, tavily=tavily, state=state)

    @mcp.tool()
    async def get_recent_news(query: str, days_back: int = 7) -> str:
        """Search recent iGaming press for sweepstakes-casino news.

        Returns up to 10 ranked news results from the last ``days_back`` days.
        The query is automatically scoped to the sweepstakes-casino domain if
        it isn't already, so callers can pass natural-language queries like
        "VGW lawsuit" or "Stake.us promo".

        Args:
            query: Natural-language news query.
            days_back: How many days back to search (default 7, max practical 30).
        """
        return await _recent_news_handler(
            cache=cache, tavily=tavily, query=query, days_back=days_back
        )

    return mcp


def _make_default_cache() -> Cache:
    return Cache(db_path=os.getenv("CACHE_DB_PATH", DEFAULT_DB_PATH))


def _make_default_tavily() -> TavilyClient:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "TAVILY_API_KEY is not set. Copy .env.example to .env and fill it in."
        )
    return TavilyClient(api_key=api_key)


def get_app() -> FastMCP:
    """Build the FastMCP app using environment-configured dependencies."""
    return build_app(cache=_make_default_cache(), tavily=_make_default_tavily())


def main() -> None:
    parser = argparse.ArgumentParser(description="MktIntelMCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="stdio for local clients (Claude Desktop), http for remote deploy.",
    )
    args = parser.parse_args()

    app = get_app()
    if args.transport == "http":
        app.run(transport="streamable-http")
    else:
        app.run(transport="stdio")


if __name__ == "__main__":
    main()
