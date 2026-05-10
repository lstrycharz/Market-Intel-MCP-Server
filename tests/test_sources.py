import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cache import Cache
from sources import (
    SourceError,
    extract_directory,
    get_directory_casinos,
    parse_directory,
)

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def lsr_markdown() -> str:
    payload = json.loads((FIXTURES / "legalsportsreport_directory.json").read_text())
    return payload["results"][0]["raw_content"]


def test_parse_directory_extracts_known_casinos(lsr_markdown: str) -> None:
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    names = {c.normalized_name for c in casinos}

    # Spot-check well-known sweepstakes brands that must appear.
    for expected in {"stake.us", "mcluck", "pulsz", "wow vegas", "high 5 casino"}:
        assert expected in names, f"missing {expected!r} from parsed directory"


def test_parse_directory_returns_at_least_thirty_casinos(lsr_markdown: str) -> None:
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    assert len(casinos) >= 30


def test_parse_directory_filters_category_pages(lsr_markdown: str) -> None:
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    names_lower = {c.normalized_name for c in casinos}
    # Navigation links to category/index pages must not become casinos.
    for non_casino in {"no deposit bonuses", "new sweeps casinos"}:
        assert non_casino not in names_lower


def test_parse_directory_dedupes_suffix_pages(lsr_markdown: str) -> None:
    """Per-casino sub-pages (e.g. /pulsz-promo-code/) must not double-count."""
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    names = [c.normalized_name for c in casinos]
    assert names.count("pulsz") == 1
    assert names.count("wow vegas") == 1


def test_parse_directory_strips_markdown_bold(lsr_markdown: str) -> None:
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    for c in casinos:
        assert "**" not in c.name


def test_parse_directory_populates_url(lsr_markdown: str) -> None:
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    for c in casinos:
        assert c.url is not None
        assert c.url.startswith("https://www.legalsportsreport.com/sweepstakes-casinos/")


async def test_extract_directory_calls_tavily_with_correct_args() -> None:
    """extract_directory wraps Tavily client and returns the raw markdown."""
    fake_client = MagicMock()
    fake_client.extract = MagicMock(
        return_value={
            "results": [{"url": "https://example.com", "raw_content": "# Hello"}],
            "failed_results": [],
        }
    )

    content = await extract_directory(
        url="https://example.com", tavily_client=fake_client
    )

    fake_client.extract.assert_called_once()
    call_kwargs = fake_client.extract.call_args.kwargs
    assert call_kwargs.get("urls") == ["https://example.com"]
    assert content == "# Hello"


async def test_extract_directory_raises_when_tavily_returns_failed_result() -> None:
    fake_client = MagicMock()
    fake_client.extract = MagicMock(
        return_value={
            "results": [],
            "failed_results": [{"url": "https://example.com", "error": "timeout"}],
        }
    )
    with pytest.raises(SourceError):
        await extract_directory(url="https://example.com", tavily_client=fake_client)


# --- get_directory_casinos: cache + fetch + stale-fallback orchestration ---

LSR_URL = "https://www.legalsportsreport.com/sweepstakes-casinos/"


def _tavily_returning(markdown: str) -> MagicMock:
    client = MagicMock()
    client.extract = MagicMock(
        return_value={"results": [{"url": LSR_URL, "raw_content": markdown}]}
    )
    return client


def _failing_tavily() -> MagicMock:
    client = MagicMock()
    client.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )
    return client


async def test_get_directory_casinos_fetches_and_caches_on_miss(
    tmp_path: Path, lsr_markdown: str
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    tavily = _tavily_returning(lsr_markdown)

    casinos, meta = await get_directory_casinos(
        cache=cache, tavily_client=tavily, url=LSR_URL, source="legalsportsreport"
    )

    assert len(casinos) >= 30
    assert meta["from_cache"] is False
    assert meta["warning"] is None
    tavily.extract.assert_called_once()


async def test_get_directory_casinos_returns_cached_when_fresh(
    tmp_path: Path, lsr_markdown: str
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    tavily = _tavily_returning(lsr_markdown)

    # First call populates cache.
    await get_directory_casinos(
        cache=cache, tavily_client=tavily, url=LSR_URL, source="legalsportsreport"
    )
    # Second call must hit cache, not Tavily.
    tavily.extract.reset_mock()
    casinos, meta = await get_directory_casinos(
        cache=cache, tavily_client=tavily, url=LSR_URL, source="legalsportsreport"
    )

    assert len(casinos) >= 30
    assert meta["from_cache"] is True
    assert meta["warning"] is None
    tavily.extract.assert_not_called()


async def test_get_directory_casinos_falls_back_to_stale_on_fetch_failure(
    tmp_path: Path, lsr_markdown: str
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    # Seed with stale value (ttl=0 means immediately stale).
    cache.set(f"directory::legalsportsreport::{LSR_URL}", lsr_markdown, ttl_seconds=0)

    tavily = _failing_tavily()
    casinos, meta = await get_directory_casinos(
        cache=cache, tavily_client=tavily, url=LSR_URL, source="legalsportsreport"
    )

    assert len(casinos) >= 30
    assert meta["from_cache"] is True
    assert meta["warning"] is not None
    assert "stale" in meta["warning"].lower()


async def test_get_directory_casinos_raises_when_no_cache_and_fetch_fails(
    tmp_path: Path,
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    tavily = _failing_tavily()

    with pytest.raises(SourceError):
        await get_directory_casinos(
            cache=cache, tavily_client=tavily, url=LSR_URL, source="legalsportsreport"
        )
