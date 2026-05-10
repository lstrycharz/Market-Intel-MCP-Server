"""Tavily-backed data layer.

Two surfaces:
- ``extract_directory(url)`` — fetches the markdown content of one of the 5
  Tier-1 directory URLs via Tavily's /extract endpoint.
- ``parse_directory(markdown, source)`` — extracts a list of ``Casino`` objects
  from the markdown for a given source.

Tier-2 web search will be added in Slice 2.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from cache import Cache
from models import Casino, NewsItem, _canonical_name


class TavilyClientProtocol(Protocol):
    def extract(self, urls: list[str], **kwargs: object) -> dict: ...
    def search(self, query: str, **kwargs: object) -> dict: ...


class SourceError(Exception):
    """Raised when an upstream data source fails (Tavily failure, no content)."""


# How long a directory page is considered fresh in the cache.
DIRECTORY_TTL_SECONDS = 24 * 60 * 60

# News searches are time-sensitive but expensive; cache briefly to absorb repeats.
NEWS_TTL_SECONDS = 60 * 60


# Slugs that appear in the LSR directory navigation but are not casinos.
_LSR_NON_CASINO_SLUGS = {
    "no-deposit-bonuses",
    "new",
    "games",  # /sweepstakes-casinos/games/ is a category page
}

# Suffixes appended to a casino's slug to point at companion sub-pages
# (e.g. "/pulsz-promo-code/", "/mcluck-no-deposit-bonus/"). The base casino
# is already linked elsewhere in the navigation, so suffix variants are dropped.
_LSR_SUFFIX_PATTERNS = (
    "-no-deposit-bonus",
    "-promo-code",
)

_LSR_LINK_RE = re.compile(
    r"\[(?P<name>[^\]]+)\]"
    r"\(https://www\.legalsportsreport\.com/sweepstakes-casinos/(?P<slug>[a-z0-9\-]+)/\)"
)

# covers.com sweepstakes-casino bonus pages.
_COVERS_LINK_RE = re.compile(
    r"\[(?P<name>[^\]]+)\]"
    r"\(https://www\.covers\.com/casino/bonuses/(?P<slug>[a-z0-9\-]+)\)"
)
# Slug patterns that indicate either a real-money brand (not sweeps) or a
# sub-page of an already-listed casino (referral codes, monthly bonus pages).
_COVERS_NON_SWEEPS_SLUG_PATTERNS = (
    # Real-money sportsbook/casino brands.
    re.compile(r"-(casino|sportsbook|sports)-promo$"),
    re.compile(r"-(casino|sportsbook|sports)-bonus$"),
    re.compile(r"-(casino|sportsbook|sports)-(promo|bonus)-code$"),
    # Sub-pages of brands we already capture via a cleaner slug.
    re.compile(r"-referral-code$"),
    re.compile(r"-(monthly|weekly|daily)(-bonus|-promo)?$"),
    re.compile(r"-free-(spins|coins)$"),
)
_COVERS_NON_CASINO_SLUGS = {"no-deposit"}

# next.io sources casinos by image alt text.
_NEXT_LOGO_RE = re.compile(r"!\[(?P<name>[^\]]+)\]\(/win/images/logo/")

# deadspin "Name Review" links.
_DEADSPIN_REVIEW_RE = re.compile(
    r"\[(?P<name>[^\]]+?)(?:\s+Review)?\]"
    r"\(https://deadspin\.com/sweepstakes-casinos/reviews/(?P<slug>[a-z0-9\-]+)/?\)"
)

# topsweepstakescasinos.eu.com /visit/<slug>/ links.
_TOPSWEEPS_VISIT_RE = re.compile(r"\(/visit/(?:usa/)?(?P<slug>[a-z0-9\-]+)/?\)")

# Marketing-suffix tokens to strip from casino names before storing.
# Captures things like "Stake.us referral code" → "Stake.us".
_NAME_TRAILING_NOISE_RE = re.compile(
    r"\s+("
    r"referral\s+code|promo\s+code|bonus\s+code|"
    r"monthly\s+bonus|weekly\s+bonus|daily\s+bonus|"
    r"free\s+(spins|coins)|"
    r"promo|bonus"
    r")$",
    re.IGNORECASE,
)


def parse_directory(markdown: str, source: str) -> list[Casino]:
    """Extract casinos from a directory page's markdown content."""
    parser = _PARSERS.get(source)
    if parser is None:
        raise ValueError(f"Unknown source: {source}")
    return parser(markdown)


@dataclass(frozen=True)
class CasinoMatch:
    """Result of looking up a user-supplied casino name in the directory."""

    exact: Casino | None
    suggestions: list[Casino]


_NAME_NOISE_TOKENS = {"casino", "casinos", "the", "us", "social"}


def _name_tokens(name: str) -> set[str]:
    """Word tokens for fuzzy matching, lowercased and noise-filtered."""
    raw = re.findall(r"[a-z0-9]+", name.lower())
    return {tok for tok in raw if tok and tok not in _NAME_NOISE_TOKENS}


def find_casino(directory: list[Casino], query: str) -> CasinoMatch:
    """Look up a casino in ``directory`` by user-supplied ``query``.

    Match strategy:
    1. Exact canonical-key equality wins ("Stake" → "Stake.us").
    2. If multiple casinos share the canonical key (e.g. "Pulsz Bingo" and
       "Pulsz Casino" both reduce when "casino"/"bingo" are filtered), or no
       exact key match exists, fall back to token overlap: any casino sharing
       at least one non-noise word token with the query is a suggestion,
       ranked by overlap count.
    """
    qkey = _canonical_name(query)
    if not qkey:
        return CasinoMatch(exact=None, suggestions=[])

    exact_matches = [c for c in directory if c.canonical_key == qkey]
    if len(exact_matches) == 1:
        return CasinoMatch(exact=exact_matches[0], suggestions=[])

    qtokens = _name_tokens(query)
    if not qtokens:
        return CasinoMatch(exact=None, suggestions=[])

    scored: list[tuple[int, Casino]] = []
    seen_keys: set[str] = set()
    for c in directory:
        if c.canonical_key in seen_keys:
            continue
        overlap = len(qtokens & _name_tokens(c.name))
        if overlap > 0:
            scored.append((overlap, c))
            seen_keys.add(c.canonical_key)

    scored.sort(key=lambda pair: (-pair[0], pair[1].name.lower()))
    return CasinoMatch(exact=None, suggestions=[c for _, c in scored[:5]])


def merge_casinos(per_source: list[list[Casino]]) -> list[Casino]:
    """Merge per-source casino lists into one deduplicated list.

    Casinos are matched by ``canonical_key``. When two entries collide:
    - keep the longer/more descriptive name as the display name,
    - union their state lists,
    - prefer the first non-null URL.

    Output is sorted by display name for stable client-side rendering.
    """
    by_key: dict[str, Casino] = {}
    for casinos in per_source:
        for c in casinos:
            key = c.canonical_key
            if not key:
                continue
            existing = by_key.get(key)
            if existing is None:
                by_key[key] = c
                continue

            display_name = c.name if len(c.name) > len(existing.name) else existing.name
            states = sorted(set(existing.states) | set(c.states))
            url = existing.url or c.url
            by_key[key] = Casino(name=display_name, states=states, url=url)

    return sorted(by_key.values(), key=lambda c: c.name.lower())


def _parse_legalsportsreport(markdown: str) -> list[Casino]:
    seen: dict[str, Casino] = {}

    for match in _LSR_LINK_RE.finditer(markdown):
        slug = match.group("slug")
        if _is_non_casino_slug(slug):
            continue

        canonical_slug = _canonical_slug(slug)
        if canonical_slug in seen:
            continue

        name = _clean_name(match.group("name"))
        if not name:
            continue

        url = f"https://www.legalsportsreport.com/sweepstakes-casinos/{canonical_slug}/"
        seen[canonical_slug] = Casino(name=name, states=[], url=url)

    return list(seen.values())


def _is_non_casino_slug(slug: str) -> bool:
    return slug in _LSR_NON_CASINO_SLUGS


def _canonical_slug(slug: str) -> str:
    """Strip companion-page suffixes so /pulsz-promo-code/ → pulsz."""
    for suffix in _LSR_SUFFIX_PATTERNS:
        if slug.endswith(suffix):
            return slug[: -len(suffix)]
    return slug


def _clean_name(name: str) -> str:
    """Strip markdown bold and trailing marketing tokens from a casino name."""
    name = name.replace("**", "").strip()
    name = _NAME_TRAILING_NOISE_RE.sub("", name).strip()
    return name


def _titlecase_slug(slug: str) -> str:
    """Best-effort name from a slug when the source provides only a slug."""
    parts = slug.replace("_", "-").split("-")
    return " ".join(p.capitalize() for p in parts if p)


def _parse_covers(markdown: str) -> list[Casino]:
    seen: dict[str, Casino] = {}
    for match in _COVERS_LINK_RE.finditer(markdown):
        slug = match.group("slug")
        if slug in _COVERS_NON_CASINO_SLUGS:
            continue
        if any(p.search(slug) for p in _COVERS_NON_SWEEPS_SLUG_PATTERNS):
            continue
        name = _clean_name(match.group("name"))
        if not name:
            continue
        if slug in seen:
            continue
        url = f"https://www.covers.com/casino/bonuses/{slug}"
        seen[slug] = Casino(name=name, states=[], url=url)
    return list(seen.values())


def _parse_next(markdown: str) -> list[Casino]:
    seen: dict[str, Casino] = {}
    for match in _NEXT_LOGO_RE.finditer(markdown):
        name = _clean_name(match.group("name"))
        if not name or name.lower() in {"next", "next.io"}:
            continue
        # Filter out generic asset names that aren't casinos (e.g. "Big Shot Games" provider).
        key = re.sub(r"[^a-z0-9]+", "", name.lower())
        if not key:
            continue
        if key in seen:
            continue
        seen[key] = Casino(name=name, states=[], url=None)
    return list(seen.values())


def _parse_deadspin(markdown: str) -> list[Casino]:
    seen: dict[str, Casino] = {}
    for match in _DEADSPIN_REVIEW_RE.finditer(markdown):
        slug = match.group("slug")
        name = _clean_name(match.group("name"))
        if not name:
            continue
        if slug in seen:
            continue
        url = f"https://deadspin.com/sweepstakes-casinos/reviews/{slug}/"
        seen[slug] = Casino(name=name, states=[], url=url)
    return list(seen.values())


_TOPSWEEPS_NON_CASINO_SLUGS = {"usa"}


def _parse_topsweepstakescasinos(markdown: str) -> list[Casino]:
    seen: dict[str, Casino] = {}
    for match in _TOPSWEEPS_VISIT_RE.finditer(markdown):
        slug = match.group("slug")
        if slug in _TOPSWEEPS_NON_CASINO_SLUGS:
            continue
        if slug in seen:
            continue
        seen[slug] = Casino(
            name=_titlecase_slug(slug),
            states=[],
            url=f"https://topsweepstakescasinos.eu.com/visit/{slug}/",
        )
    return list(seen.values())


_PARSERS: dict[str, Callable[[str], list[Casino]]] = {
    "legalsportsreport": _parse_legalsportsreport,
    "covers": _parse_covers,
    "next": _parse_next,
    "deadspin": _parse_deadspin,
    "topsweepstakescasinos": _parse_topsweepstakescasinos,
}


# Public registry: stable source name → URL. Order is the order in which
# results appear when there's a tie in merge_casinos (rare).
DIRECTORY_SOURCES: dict[str, str] = {
    "legalsportsreport": "https://www.legalsportsreport.com/sweepstakes-casinos/",
    "covers": "https://www.covers.com/casino/sweepstakes",
    "next": "https://next.io/sweepstakes-casinos-us/",
    "deadspin": "https://deadspin.com/sweepstakes-casinos/",
    "topsweepstakescasinos": "https://topsweepstakescasinos.eu.com/",
}


async def extract_directory(
    url: str, tavily_client: TavilyClientProtocol
) -> str:
    """Call Tavily /extract for ``url``, return raw markdown content.

    Raises ``SourceError`` if Tavily returns no successful result.
    """
    response = tavily_client.extract(
        urls=[url], extract_depth="advanced", format="markdown"
    )
    results = response.get("results") or []
    if not results:
        failed = response.get("failed_results") or []
        reason = failed[0].get("error") if failed else "no results"
        raise SourceError(f"Tavily extract failed for {url}: {reason}")
    return results[0].get("raw_content", "")


def _directory_cache_key(source: str, url: str) -> str:
    return f"directory::{source}::{url}"


async def get_directory_casinos(
    *,
    cache: Cache,
    tavily_client: TavilyClientProtocol,
    url: str,
    source: str,
) -> tuple[list[Casino], dict[str, Any]]:
    """Return parsed casinos for a directory URL with cache + stale-fallback.

    Resolution order:
    1. Fresh cache hit → return cached, no fetch.
    2. No cache or stale → call Tavily; on success refresh cache and return.
    3. Tavily fails AND a stale cache entry exists → return stale + warning.
    4. Tavily fails AND no cache → raise ``SourceError``.

    Returns ``(casinos, meta)`` where ``meta`` is a dict with ``from_cache``
    (bool) and ``warning`` (str | None) — surfaced to MCP clients so they can
    distinguish fresh data from stale fallback.
    """
    key = _directory_cache_key(source, url)
    entry = cache.get(key)

    if entry is not None and entry.is_fresh:
        return parse_directory(entry.value, source=source), {
            "from_cache": True,
            "warning": None,
        }

    try:
        markdown = await extract_directory(url=url, tavily_client=tavily_client)
    except SourceError:
        if entry is None:
            raise
        warning = (
            f"Source unavailable; returning stale data "
            f"({int(entry.age_seconds)}s old)."
        )
        return parse_directory(entry.value, source=source), {
            "from_cache": True,
            "warning": warning,
        }

    cache.set(key, markdown, ttl_seconds=DIRECTORY_TTL_SECONDS)
    return parse_directory(markdown, source=source), {
        "from_cache": False,
        "warning": None,
    }


async def get_all_directory_casinos(
    *,
    cache: Cache,
    tavily_client: TavilyClientProtocol,
) -> tuple[list[Casino], dict[str, Any]]:
    """Fetch all 5 directory sources, merge, dedupe.

    Per-source failures are tolerated: if a source can't be fetched and has
    no cache entry, it's listed in ``meta["sources_failed"]`` and a warning
    is included. The merge proceeds with whatever sources succeeded.

    Raises ``SourceError`` only when *every* source fails (nothing to return).
    """
    per_source: list[list[Casino]] = []
    failed: list[str] = []
    stale: list[str] = []

    for source, url in DIRECTORY_SOURCES.items():
        try:
            casinos, source_meta = await get_directory_casinos(
                cache=cache, tavily_client=tavily_client, url=url, source=source
            )
        except SourceError:
            failed.append(source)
            continue
        per_source.append(casinos)
        if source_meta.get("warning"):
            stale.append(source)

    if not per_source:
        raise SourceError(
            f"All directory sources failed: {', '.join(failed)}"
        )

    merged = merge_casinos(per_source)

    warning_parts = []
    if failed:
        warning_parts.append(f"unavailable: {', '.join(failed)}")
    if stale:
        warning_parts.append(f"stale: {', '.join(stale)}")
    warning = ("; ".join(warning_parts)) if warning_parts else None

    return merged, {
        "sources_total": len(DIRECTORY_SOURCES),
        "sources_succeeded": len(per_source),
        "sources_failed": failed,
        "sources_stale": stale,
        "warning": warning,
    }


# --- Tier 2: web search via Tavily ---


# TTLs for the different kinds of searches the tools issue. State legality
# changes slowly; promotions change often; reviews are stable for a while.
STATE_LEGALITY_TTL_SECONDS = 24 * 60 * 60
PROMOTIONS_TTL_SECONDS = 6 * 60 * 60
REVIEWS_TTL_SECONDS = 7 * 24 * 60 * 60


async def search_web(
    *,
    query: str,
    days_back: int | None,
    tavily_client: TavilyClientProtocol,
    topic: str = "news",
) -> list[NewsItem]:
    """Call Tavily /search and parse results into ``NewsItem``.

    ``days_back=None`` removes the recency filter — useful for evergreen
    queries like "is sweepstakes legal in California".
    Raises ``SourceError`` if Tavily errors out (quota, auth, network).
    """
    kwargs: dict[str, object] = {
        "query": query,
        "topic": topic,
        "max_results": 10,
        "include_raw_content": False,
    }
    if days_back is not None:
        kwargs["days"] = days_back
    try:
        response = tavily_client.search(**kwargs)
    except Exception as exc:  # tavily client raises bare Exception subclasses
        raise SourceError(f"Tavily search failed for {query!r}: {exc}") from exc

    return [_news_item_from_result(r) for r in (response.get("results") or [])]


def _news_item_from_result(r: dict) -> NewsItem:
    return NewsItem(
        title=r.get("title", "") or "",
        url=r.get("url", "") or "",
        snippet=r.get("content", "") or "",
        published_date=r.get("published_date"),
        score=float(r.get("score") or 0.0),
    )


def _search_cache_key(*, key_prefix: str, topic: str, days_back: int | None, query: str) -> str:
    window = "all" if days_back is None else str(days_back)
    return f"{key_prefix}::{topic}::{window}::{query.strip().lower()}"


async def cached_search(
    *,
    cache: Cache,
    tavily_client: TavilyClientProtocol,
    query: str,
    days_back: int | None,
    ttl_seconds: int,
    key_prefix: str,
    topic: str = "news",
) -> tuple[list[NewsItem], dict[str, Any]]:
    """Generic cache + search + stale-fallback for any Tavily search.

    Each ``(key_prefix, topic, days_back, query)`` combination caches
    independently so that, e.g., the news tool, the promotions tool and the
    state-legality tool never collide on the same cache row.
    """
    key = _search_cache_key(
        key_prefix=key_prefix, topic=topic, days_back=days_back, query=query
    )
    entry = cache.get(key)

    if entry is not None and entry.is_fresh:
        items = [NewsItem(**item) for item in json.loads(entry.value)]
        return items, {"from_cache": True, "warning": None}

    try:
        items = await search_web(
            query=query,
            days_back=days_back,
            tavily_client=tavily_client,
            topic=topic,
        )
    except SourceError:
        if entry is None:
            raise
        items = [NewsItem(**item) for item in json.loads(entry.value)]
        warning = (
            f"Search unavailable; returning stale results "
            f"({int(entry.age_seconds)}s old)."
        )
        return items, {"from_cache": True, "warning": warning}

    cache.set(
        key,
        json.dumps([i.to_dict() for i in items]),
        ttl_seconds=ttl_seconds,
    )
    return items, {"from_cache": False, "warning": None}


async def get_recent_news_items(
    *,
    cache: Cache,
    tavily_client: TavilyClientProtocol,
    query: str,
    days_back: int,
) -> tuple[list[NewsItem], dict[str, Any]]:
    """News-tool wrapper around ``cached_search``."""
    return await cached_search(
        cache=cache,
        tavily_client=tavily_client,
        query=query,
        days_back=days_back,
        ttl_seconds=NEWS_TTL_SECONDS,
        key_prefix="news",
        topic="news",
    )


# Kept for backward-compat with existing tests that import it.
def _news_cache_key(query: str, days_back: int) -> str:
    return _search_cache_key(
        key_prefix="news", topic="news", days_back=days_back, query=query
    )
