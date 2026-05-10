import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cache import Cache
from mcp_server import LSR_URL, _list_casinos_handler, _recent_news_handler

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def lsr_markdown() -> str:
    return json.loads((FIXTURES / "legalsportsreport_directory.json").read_text())[
        "results"
    ][0]["raw_content"]


@pytest.fixture
def search_response() -> dict:
    return json.loads((FIXTURES / "search_sweepstakes_news.json").read_text())


@pytest.fixture
def cache_with_directory(tmp_path: Path, lsr_markdown: str) -> Cache:
    cache = Cache(db_path=tmp_path / "c.db")
    cache.set(
        f"directory::legalsportsreport::{LSR_URL}",
        lsr_markdown,
        ttl_seconds=3600,
    )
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
    assert "from_cache" in payload
    assert "warning" in payload
    assert payload["count"] == len(payload["casinos"])
    assert payload["count"] >= 30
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
    assert payload["count"] >= 30


async def test_list_casinos_state_filter_normalizes_input(
    cache_with_directory: Cache,
) -> None:
    """Lowercase input still works."""
    raw = await _list_casinos_handler(
        cache=cache_with_directory, tavily=_unused_tavily(), state="tx"
    )
    payload = json.loads(raw)
    assert payload["count"] >= 30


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
    tmp_path: Path, lsr_markdown: str
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    # Seed stale.
    cache.set(
        f"directory::legalsportsreport::{LSR_URL}",
        lsr_markdown,
        ttl_seconds=0,
    )
    failing_tavily = MagicMock()
    failing_tavily.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )

    raw = await _list_casinos_handler(
        cache=cache, tavily=failing_tavily, state=None
    )
    payload = json.loads(raw)
    assert payload["from_cache"] is True
    assert payload["warning"] is not None
    assert "stale" in payload["warning"].lower()
