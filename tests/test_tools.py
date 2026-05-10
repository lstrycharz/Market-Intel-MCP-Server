import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cache import Cache
from mcp_server import (
    RESOURCES,
    _check_state_handler,
    _compare_casinos_handler,
    _list_casinos_handler,
    _load_resource,
    _promotions_handler,
    _recent_news_handler,
)
from sources import DIRECTORY_SOURCES

# Map of source name → fixture filename for seeding the cache in tests.
_SOURCE_FIXTURES = {
    "legalsportsreport": "legalsportsreport_directory",
    "covers": "covers_directory",
    "next": "next_directory",
    "deadspin": "deadspin_directory",
    "topsweepstakescasinos": "topsweepstakescasinos_directory",
}

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def lsr_markdown() -> str:
    return json.loads((FIXTURES / "legalsportsreport_directory.json").read_text())[
        "results"
    ][0]["raw_content"]


@pytest.fixture
def search_response() -> dict:
    return json.loads((FIXTURES / "search_sweepstakes_news.json").read_text())


def _seed_all_directories(cache: Cache, ttl_seconds: int = 3600) -> None:
    for source, url in DIRECTORY_SOURCES.items():
        markdown = json.loads(
            (FIXTURES / f"{_SOURCE_FIXTURES[source]}.json").read_text()
        )["results"][0]["raw_content"]
        cache.set(f"directory::{source}::{url}", markdown, ttl_seconds=ttl_seconds)


@pytest.fixture
def cache_with_directory(tmp_path: Path) -> Cache:
    cache = Cache(db_path=tmp_path / "c.db")
    _seed_all_directories(cache)
    return cache


def _unused_tavily() -> MagicMock:
    """Tavily client that fails the test if called (forces cache hits)."""
    client = MagicMock()
    client.extract = MagicMock(side_effect=AssertionError("Tavily must not be called"))
    return client


async def test_list_casinos_returns_valid_json_with_expected_shape(
    cache_with_directory: Cache,
) -> None:
    raw = await _list_casinos_handler(
        cache=cache_with_directory, tavily=_unused_tavily(), state=None
    )
    payload = json.loads(raw)

    assert "casinos" in payload
    assert "count" in payload
    assert "sources_succeeded" in payload
    assert "sources_total" in payload
    assert "sources_failed" in payload
    assert "warning" in payload
    assert payload["count"] == len(payload["casinos"])
    # All 5 sources cached: merged set should be ≥ 80.
    assert payload["count"] >= 80
    assert payload["sources_succeeded"] == payload["sources_total"]
    assert payload["sources_failed"] == []
    for c in payload["casinos"]:
        assert "name" in c
        assert "states" in c
        assert "url" in c


async def test_list_casinos_includes_unknown_states_when_filtering(
    cache_with_directory: Cache,
) -> None:
    """With no per-casino state data yet, a state filter should not hide casinos
    whose state availability is unknown (states == [])."""
    raw = await _list_casinos_handler(
        cache=cache_with_directory, tavily=_unused_tavily(), state="TX"
    )
    payload = json.loads(raw)
    assert payload["count"] >= 80


async def test_list_casinos_state_filter_normalizes_input(
    cache_with_directory: Cache,
) -> None:
    """Lowercase input still works."""
    raw = await _list_casinos_handler(
        cache=cache_with_directory, tavily=_unused_tavily(), state="tx"
    )
    payload = json.loads(raw)
    assert payload["count"] >= 80


async def test_recent_news_returns_valid_json_with_expected_shape(
    tmp_path: Path, search_response: dict
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    tavily = MagicMock()
    tavily.search = MagicMock(return_value=search_response)

    raw = await _recent_news_handler(
        cache=cache, tavily=tavily, query="sweepstakes casino", days_back=7
    )
    payload = json.loads(raw)

    assert "items" in payload
    assert "count" in payload
    assert "from_cache" in payload
    assert "warning" in payload
    assert payload["count"] == len(payload["items"])
    assert payload["count"] >= 1
    for item in payload["items"]:
        assert "title" in item
        assert "url" in item
        assert "snippet" in item
        assert "score" in item


async def test_recent_news_handles_quota_failure_with_no_cache(
    tmp_path: Path,
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    failing = MagicMock()
    failing.search = MagicMock(side_effect=Exception("quota exceeded"))

    raw = await _recent_news_handler(
        cache=cache, tavily=failing, query="x", days_back=7
    )
    payload = json.loads(raw)
    assert "error" in payload


async def test_list_casinos_surfaces_stale_warning_in_payload(
    tmp_path: Path,
) -> None:
    """If every source's cache is stale and Tavily is down, we still return
    casinos but the payload surfaces a 'stale' warning so the LLM can disclose
    data freshness to the user."""
    cache = Cache(db_path=tmp_path / "c.db")
    _seed_all_directories(cache, ttl_seconds=0)  # everything immediately stale
    failing_tavily = MagicMock()
    failing_tavily.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )

    raw = await _list_casinos_handler(
        cache=cache, tavily=failing_tavily, state=None
    )
    payload = json.loads(raw)
    assert payload["count"] >= 80
    assert payload["warning"] is not None
    assert "stale" in payload["warning"].lower()


# --- Resources (Slice 4) ---


@pytest.mark.parametrize("slug", ["state-regulations", "glossary", "icp-archetypes"])
def test_resource_loads_substantive_content(slug: str) -> None:
    content = _load_resource(slug)
    # Each resource should be a non-trivial markdown file with a heading.
    assert content.startswith("#")
    assert len(content) > 500
    # Frequently-referenced terms must appear, so the LLM can ground answers.
    if slug == "glossary":
        assert "Sweeps Coins" in content
        assert "AMOE" in content
    if slug == "state-regulations":
        assert "California" in content or "Washington" in content
    if slug == "icp-archetypes":
        assert "Whale" in content or "Casual" in content


def test_resources_registry_exposes_three_resources() -> None:
    assert set(RESOURCES) == {"state-regulations", "glossary", "icp-archetypes"}


def test_loading_unknown_resource_raises() -> None:
    with pytest.raises(KeyError):
        _load_resource("does-not-exist")


# --- Slice 3 tools: state availability, promotions, compare ---


def _tavily_for_search(payload: dict) -> MagicMock:
    """Tavily client where search() returns ``payload`` and extract() is unused."""
    client = MagicMock()
    client.search = MagicMock(return_value=payload)
    client.extract = MagicMock(side_effect=AssertionError("extract should not be called"))
    return client


async def test_check_state_returns_legality_summary_and_sources(
    cache_with_directory: Cache, search_response: dict
) -> None:
    tavily = MagicMock()
    tavily.search = MagicMock(return_value=search_response)

    raw = await _check_state_handler(
        cache=cache_with_directory, tavily=tavily, state="CA"
    )
    payload = json.loads(raw)

    assert payload["state_input"] == "CA"
    assert "casinos_known_to_operate" in payload
    assert "sources" in payload
    assert payload["count_sources"] == len(payload["sources"])
    # We have no per-casino state data yet, so the directory portion lists
    # all casinos with unknown state coverage.
    assert isinstance(payload["casinos_known_to_operate"], list)


async def test_check_state_normalizes_input_and_caches(
    cache_with_directory: Cache, search_response: dict
) -> None:
    """A second call with the same state hits cache (Tavily not invoked)."""
    tavily = MagicMock()
    tavily.search = MagicMock(return_value=search_response)
    await _check_state_handler(
        cache=cache_with_directory, tavily=tavily, state="ca"
    )
    tavily.search.reset_mock()
    raw = await _check_state_handler(
        cache=cache_with_directory, tavily=tavily, state="CA"
    )
    payload = json.loads(raw)
    assert payload["from_cache"] is True
    tavily.search.assert_not_called()


async def test_promotions_returns_results_for_known_casino(
    cache_with_directory: Cache, search_response: dict
) -> None:
    tavily = MagicMock()
    tavily.search = MagicMock(return_value=search_response)

    raw = await _promotions_handler(
        cache=cache_with_directory, tavily=tavily, casino_name="Stake.us"
    )
    payload = json.loads(raw)

    assert payload["matched"] is True
    assert payload["casino"]["name"] == "Stake.us"
    assert payload["count"] == len(payload["promotions"])
    assert len(payload["promotions"]) >= 1


async def test_promotions_returns_suggestions_for_unknown_casino(
    cache_with_directory: Cache,
) -> None:
    tavily = MagicMock()
    tavily.search = MagicMock(side_effect=AssertionError("should not search if no match"))

    raw = await _promotions_handler(
        cache=cache_with_directory, tavily=tavily, casino_name="Pulsz Sports"
    )
    payload = json.loads(raw)

    assert payload["matched"] is False
    assert "suggestions" in payload
    # At least one Pulsz brand should be suggested.
    assert any("pulsz" in s["name"].lower() for s in payload["suggestions"])
    assert payload["promotions"] == []


async def test_compare_casinos_returns_coverage_for_both(
    cache_with_directory: Cache, search_response: dict
) -> None:
    tavily = MagicMock()
    tavily.search = MagicMock(return_value=search_response)

    raw = await _compare_casinos_handler(
        cache=cache_with_directory,
        tavily=tavily,
        casino_a="Stake.us",
        casino_b="McLuck Casino",
    )
    payload = json.loads(raw)

    assert payload["casino_a"]["matched"] is True
    assert payload["casino_b"]["matched"] is True
    assert payload["casino_a"]["casino"]["name"] == "Stake.us"
    assert payload["casino_b"]["casino"]["name"] == "McLuck Casino"
    assert "recent_coverage" in payload["casino_a"]
    assert "recent_coverage" in payload["casino_b"]


async def test_check_state_falls_back_to_stale_search_on_quota_exhaustion(
    cache_with_directory: Cache, search_response: dict
) -> None:
    """First call seeds the cache; second call (with a failing Tavily) should
    surface the stale-warning rather than 5xxing the LLM."""
    seeded_tavily = MagicMock()
    seeded_tavily.search = MagicMock(return_value=search_response)
    await _check_state_handler(
        cache=cache_with_directory, tavily=seeded_tavily, state="CA"
    )
    # Force every cached search row stale by re-setting with ttl=0.
    # Easier: monkey-patch the entry timestamps. Simpler still: clear from_cache
    # path with a quota-exhausted Tavily and confirm the existing cache entry
    # gets returned.
    from sources import _search_cache_key, STATE_LEGALITY_TTL_SECONDS

    key = _search_cache_key(
        key_prefix="state",
        topic="general",
        days_back=None,
        query="is sweepstakes casino legal in CA 2026",
    )
    entry = cache_with_directory.get(key)
    assert entry is not None  # sanity check that the cache key matches
    cache_with_directory.set(key, entry.value, ttl_seconds=0)

    failing = MagicMock()
    failing.search = MagicMock(side_effect=Exception("quota exceeded"))

    raw = await _check_state_handler(
        cache=cache_with_directory, tavily=failing, state="CA"
    )
    payload = json.loads(raw)
    assert payload["count_sources"] >= 1
    assert payload["from_cache"] is True
    assert payload["warning"] is not None
    assert "stale" in payload["warning"].lower()


async def test_compare_casinos_reports_unknown_brand(
    cache_with_directory: Cache,
) -> None:
    tavily = MagicMock()
    tavily.search = MagicMock(side_effect=AssertionError("should not search if a side has no match"))

    raw = await _compare_casinos_handler(
        cache=cache_with_directory,
        tavily=tavily,
        casino_a="Stake.us",
        casino_b="Totally Made Up Casino XYZ",
    )
    payload = json.loads(raw)

    # Side A is known but side B isn't, so we don't issue any searches at all
    # and let the LLM decide whether to retry with a corrected name.
    assert payload["casino_b"]["matched"] is False
    assert "error" in payload


async def test_list_casinos_reports_partial_source_failure(tmp_path: Path) -> None:
    """One source down + no cache for it: tool still returns merged casinos
    from the remaining sources and reports the failed source."""
    cache = Cache(db_path=tmp_path / "c.db")
    # Seed 4 of 5 sources; covers is intentionally absent from cache.
    for source, url in DIRECTORY_SOURCES.items():
        if source == "covers":
            continue
        markdown = json.loads(
            (FIXTURES / f"{_SOURCE_FIXTURES[source]}.json").read_text()
        )["results"][0]["raw_content"]
        cache.set(f"directory::{source}::{url}", markdown, ttl_seconds=3600)

    tavily = MagicMock()
    tavily.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )

    raw = await _list_casinos_handler(cache=cache, tavily=tavily, state=None)
    payload = json.loads(raw)
    assert "covers" in payload["sources_failed"]
    assert payload["sources_succeeded"] == 4
    assert payload["count"] >= 60  # 4 sources still merged
    assert payload["warning"] is not None
    assert "covers" in payload["warning"]
