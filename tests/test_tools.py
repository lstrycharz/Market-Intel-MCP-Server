import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cache import Cache
from mcp_server import _list_casinos_handler, _recent_news_handler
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
