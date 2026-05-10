"""FastMCP server exposing sweepstakes casino market intelligence.

Run as:
    python mcp_server.py --transport stdio   # local (Claude Desktop, Claude Code)
    python mcp_server.py --transport http    # remote (Modal, public URL)
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.streamable_http import TransportSecuritySettings
from tavily import TavilyClient

from cache import Cache
from sources import (
    DIRECTORY_SOURCES,
    PROMOTIONS_TTL_SECONDS,
    REVIEWS_TTL_SECONDS,
    STATE_LEGALITY_TTL_SECONDS,
    SourceError,
    TavilyClientProtocol,
    cached_search,
    find_casino,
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

# --- Static markdown resources ---
# The 3 reference docs surfaced via the MCP resource API. Located alongside
# this file so they ship with the Python package whether running locally or
# from a Modal container.
_RESOURCES_DIR = Path(__file__).parent / "resources"
RESOURCES: dict[str, dict[str, str]] = {
    "state-regulations": {
        "uri": "resource://docs/state-regulations",
        "name": "US Sweepstakes Casino Regulatory Status",
        "filename": "state-regulations.md",
        "description": (
            "Snapshot of US state-by-state sweepstakes legality. Use to ground "
            "answers about whether sweepstakes casinos can operate or pay out "
            "in a given state."
        ),
    },
    "glossary": {
        "uri": "resource://docs/glossary",
        "name": "Sweepstakes Casino Glossary",
        "filename": "glossary.md",
        "description": (
            "Vocabulary reference (Gold Coins, Sweeps Coins, AMOE, playthrough, "
            "operators, bonus types). Use when interpreting directory listings, "
            "promo descriptions, or player questions."
        ),
    },
    "icp-archetypes": {
        "uri": "resource://docs/icp-archetypes",
        "name": "Sweepstakes Player Archetypes",
        "filename": "icp-archetypes.md",
        "description": (
            "Player segment archetypes (Casual, Bonus Hunter, Daily Grinder, "
            "Whale, Skeptical Newcomer). Use to ground recommendations and "
            "operator strategy analysis."
        ),
    },
}


def _load_resource(slug: str) -> str:
    """Read the markdown content of a registered resource by slug."""
    if slug not in RESOURCES:
        raise KeyError(f"Unknown resource: {slug}")
    path = _RESOURCES_DIR / RESOURCES[slug]["filename"]
    return path.read_text(encoding="utf-8")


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


async def _check_state_handler(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    state: str,
) -> str:
    """Combine directory data + a web search for current legal status."""
    directory_casinos: list = []
    directory_warning: str | None = None
    try:
        directory_casinos, dir_meta = await get_all_directory_casinos(
            cache=cache, tavily_client=tavily
        )
        directory_warning = dir_meta["warning"]
    except SourceError as exc:
        directory_warning = f"directory unavailable: {exc}"

    state_input = state.strip()
    state_label = state_input.upper() if len(state_input) == 2 else state_input
    query = f"is sweepstakes casino legal in {state_label} 2026"

    try:
        items, search_meta = await cached_search(
            cache=cache,
            tavily_client=tavily,
            query=query,
            days_back=None,  # legality is evergreen, not news-windowed
            ttl_seconds=STATE_LEGALITY_TTL_SECONDS,
            key_prefix="state",
            topic="general",
        )
    except SourceError as exc:
        return json.dumps(
            {"error": f"Search unavailable and no cached data: {exc}"}
        )

    # Best-effort filter: directory casinos whose states list says yes.
    state_norm = state_label.upper() if len(state_input) == 2 else state_label
    casinos_known = [
        c.to_dict() for c in directory_casinos if state_norm in c.states
    ]

    return json.dumps(
        {
            "state_input": state_input,
            "casinos_known_to_operate": casinos_known,
            "directory_size": len(directory_casinos),
            "directory_warning": directory_warning,
            "sources": [i.to_dict() for i in items],
            "count_sources": len(items),
            "from_cache": search_meta["from_cache"],
            "warning": search_meta["warning"],
        }
    )


async def _promotions_handler(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    casino_name: str,
) -> str:
    """Look up a casino in the directory; if matched, search for current promos."""
    try:
        directory_casinos, _ = await get_all_directory_casinos(
            cache=cache, tavily_client=tavily
        )
    except SourceError as exc:
        return json.dumps(
            {"error": f"Directory unavailable: {exc}"}
        )

    match = find_casino(directory_casinos, casino_name)
    if match.exact is None:
        return json.dumps(
            {
                "matched": False,
                "query": casino_name,
                "suggestions": [c.to_dict() for c in match.suggestions],
                "promotions": [],
                "hint": (
                    "No exact match in the directory. Try one of the suggestions, "
                    "or call list_sweeps_casinos to browse all known casinos."
                ),
            }
        )

    casino = match.exact
    query = f"{casino.name} sweepstakes casino promotions bonus 2026"
    try:
        items, search_meta = await cached_search(
            cache=cache,
            tavily_client=tavily,
            query=query,
            days_back=30,
            ttl_seconds=PROMOTIONS_TTL_SECONDS,
            key_prefix="promotions",
            topic="general",
        )
    except SourceError as exc:
        return json.dumps(
            {"error": f"Search unavailable and no cached data: {exc}"}
        )

    return json.dumps(
        {
            "matched": True,
            "casino": casino.to_dict(),
            "promotions": [i.to_dict() for i in items],
            "count": len(items),
            "from_cache": search_meta["from_cache"],
            "warning": search_meta["warning"],
        }
    )


async def _coverage_for(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    casino,
) -> tuple[list[dict], dict]:
    items, meta = await cached_search(
        cache=cache,
        tavily_client=tavily,
        query=f"{casino.name} sweepstakes casino review 2026",
        days_back=90,
        ttl_seconds=REVIEWS_TTL_SECONDS,
        key_prefix="reviews",
        topic="general",
    )
    return [i.to_dict() for i in items], meta


async def _compare_casinos_handler(
    *,
    cache: Cache,
    tavily: TavilyClientProtocol,
    casino_a: str,
    casino_b: str,
) -> str:
    """Side-by-side: directory entries + recent web coverage for both casinos."""
    try:
        directory, _ = await get_all_directory_casinos(
            cache=cache, tavily_client=tavily
        )
    except SourceError as exc:
        return json.dumps({"error": f"Directory unavailable: {exc}"})

    match_a = find_casino(directory, casino_a)
    match_b = find_casino(directory, casino_b)

    side_a = {
        "matched": match_a.exact is not None,
        "query": casino_a,
        "casino": match_a.exact.to_dict() if match_a.exact else None,
        "suggestions": [c.to_dict() for c in match_a.suggestions],
    }
    side_b = {
        "matched": match_b.exact is not None,
        "query": casino_b,
        "casino": match_b.exact.to_dict() if match_b.exact else None,
        "suggestions": [c.to_dict() for c in match_b.suggestions],
    }

    if match_a.exact is None or match_b.exact is None:
        return json.dumps(
            {
                "casino_a": side_a,
                "casino_b": side_b,
                "error": (
                    "One or both casinos not found in the directory. Try one of "
                    "the suggested names or call list_sweeps_casinos to browse."
                ),
            }
        )

    coverage_a, meta_a = await _coverage_for(
        cache=cache, tavily=tavily, casino=match_a.exact
    )
    coverage_b, meta_b = await _coverage_for(
        cache=cache, tavily=tavily, casino=match_b.exact
    )
    side_a["recent_coverage"] = coverage_a
    side_b["recent_coverage"] = coverage_b

    return json.dumps(
        {
            "casino_a": side_a,
            "casino_b": side_b,
            "from_cache": meta_a["from_cache"] and meta_b["from_cache"],
            "warning": meta_a["warning"] or meta_b["warning"],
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
    async def check_state_availability(state: str) -> str:
        """Report current legal status of sweepstakes casinos in a US state.

        Combines directory data (casinos known to operate there) with a fresh
        web search summarizing the legal/regulatory status. Use this before
        recommending a casino to a player in a specific state.

        Args:
            state: Two-letter US state code (e.g. "CA") or full state name
                (e.g. "California"). Both forms are accepted.
        """
        return await _check_state_handler(cache=cache, tavily=tavily, state=state)

    @mcp.tool()
    async def get_casino_promotions(casino_name: str) -> str:
        """Find current sign-up bonuses and promotions for a casino.

        Verifies the casino exists in the merged directory before issuing a
        web search. If the casino isn't recognized, returns name suggestions
        from the directory so the caller can retry.

        Args:
            casino_name: Casino brand name. Fuzzy matching is applied so
                "Stake", "Stake.us", and "stake us" all resolve to Stake.us.
        """
        return await _promotions_handler(
            cache=cache, tavily=tavily, casino_name=casino_name
        )

    @mcp.tool()
    async def compare_casinos(casino_a: str, casino_b: str) -> str:
        """Side-by-side comparison of two sweepstakes casinos.

        Verifies both casinos exist in the directory, then pulls recent web
        coverage (reviews, comparisons, ranking lists) for each. The LLM can
        synthesize this into a structured comparison for the user.

        Args:
            casino_a: Name of the first casino (fuzzy-matched).
            casino_b: Name of the second casino (fuzzy-matched).
        """
        return await _compare_casinos_handler(
            cache=cache, tavily=tavily, casino_a=casino_a, casino_b=casino_b
        )

    # Static markdown resources. Each is registered with a stable URI so MCP
    # clients can pull them as context (Claude Desktop's "Add from MCP" UI).
    @mcp.resource(
        RESOURCES["state-regulations"]["uri"],
        name=RESOURCES["state-regulations"]["name"],
        description=RESOURCES["state-regulations"]["description"],
        mime_type="text/markdown",
    )
    def state_regulations_resource() -> str:
        return _load_resource("state-regulations")

    @mcp.resource(
        RESOURCES["glossary"]["uri"],
        name=RESOURCES["glossary"]["name"],
        description=RESOURCES["glossary"]["description"],
        mime_type="text/markdown",
    )
    def glossary_resource() -> str:
        return _load_resource("glossary")

    @mcp.resource(
        RESOURCES["icp-archetypes"]["uri"],
        name=RESOURCES["icp-archetypes"]["name"],
        description=RESOURCES["icp-archetypes"]["description"],
        mime_type="text/markdown",
    )
    def icp_archetypes_resource() -> str:
        return _load_resource("icp-archetypes")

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
