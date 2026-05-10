"""Tavily-backed data layer.

Two surfaces:
- ``extract_directory(url)`` — fetches the markdown content of one of the 5
  Tier-1 directory URLs via Tavily's /extract endpoint.
- ``parse_directory(markdown, source)`` — extracts a list of ``Casino`` objects
  from the markdown for a given source.

Tier-2 web search will be added in Slice 2.
"""

from __future__ import annotations

import re
from typing import Any, Protocol

from cache import Cache
from models import Casino


class TavilyClientProtocol(Protocol):
    def extract(self, urls: list[str], **kwargs: object) -> dict: ...


class SourceError(Exception):
    """Raised when an upstream data source fails (Tavily failure, no content)."""


# How long a directory page is considered fresh in the cache.
DIRECTORY_TTL_SECONDS = 24 * 60 * 60


# Slugs that appear in the LSR directory navigation but are not casinos.
_LSR_NON_CASINO_SLUGS = {
    "no-deposit-bonuses",
    "new",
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


def parse_directory(markdown: str, source: str) -> list[Casino]:
    """Extract casinos from a directory page's markdown content."""
    if source == "legalsportsreport":
        return _parse_legalsportsreport(markdown)
    raise ValueError(f"Unknown source: {source}")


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
    return name.replace("**", "").strip()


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
