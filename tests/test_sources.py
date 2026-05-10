import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from cache import Cache
from models import Casino
from sources import (
    DIRECTORY_SOURCES,
    SourceError,
    extract_directory,
    find_casino,
    get_all_directory_casinos,
    get_directory_casinos,
    get_recent_news_items,
    merge_casinos,
    parse_directory,
    search_web,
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


def test_parse_directory_filters_games_slug(lsr_markdown: str) -> None:
    """The /sweepstakes-casinos/games/ link is a category page, not a casino."""
    casinos = parse_directory(lsr_markdown, source="legalsportsreport")
    keys = {c.canonical_key for c in casinos}
    assert "sweepstakescasinogames" not in keys
    assert "games" not in keys


# --- per-source parsers (Slice 2: 4 new sources) ---


def _markdown(name: str) -> str:
    return json.loads((FIXTURES / f"{name}.json").read_text())["results"][0][
        "raw_content"
    ]


@pytest.mark.parametrize(
    "fixture, source, must_have",
    [
        ("covers_directory", "covers", {"stake", "mcluck", "pulsz"}),
        ("next_directory", "next", {"stake", "mcluck", "pulsz"}),
        ("deadspin_directory", "deadspin", {"stake", "mcluck"}),
        ("topsweepstakescasinos_directory", "topsweepstakescasinos", {"pulsz", "mcluck"}),
    ],
)
def test_parse_directory_returns_known_brands_per_source(
    fixture: str, source: str, must_have: set[str]
) -> None:
    casinos = parse_directory(_markdown(fixture), source=source)
    keys = {c.canonical_key for c in casinos}
    assert len(casinos) >= 5, f"{source}: expected ≥5 casinos, got {len(casinos)}"
    missing = must_have - keys
    assert not missing, f"{source}: missing {missing}; got {sorted(keys)[:20]}"


def test_parse_directory_unknown_source_raises() -> None:
    with pytest.raises(ValueError):
        parse_directory("any markdown", source="bogus")


def test_parse_covers_filters_known_subpage_leaks() -> None:
    """Regression: the live merged list previously surfaced 'Stake monthly',
    'McLuck referral code', and 'Stake.us referral code' as separate casinos.
    These are sub-pages of brands already in the directory."""
    casinos = parse_directory(_markdown("covers_directory"), source="covers")
    names = {c.name.lower() for c in casinos}
    for bad in {"stake monthly", "mcluck referral code", "stake.us referral code"}:
        assert bad not in names, f"sub-page leak {bad!r} not filtered"


# --- find_casino: fuzzy lookup against the merged directory ---


def _sample_directory() -> list[Casino]:
    return [
        Casino(name="Stake.us", states=[], url="https://example.com/stake"),
        Casino(name="McLuck Casino", states=[], url="https://example.com/mcluck"),
        Casino(name="WOW Vegas", states=[], url="https://example.com/wowvegas"),
        Casino(name="Pulsz Bingo", states=[], url="https://example.com/pulsz-bingo"),
        Casino(name="Pulsz Casino", states=[], url="https://example.com/pulsz"),
    ]


def test_find_casino_exact_canonical_key_match() -> None:
    match = find_casino(_sample_directory(), "Stake")
    assert match.exact is not None
    assert match.exact.name == "Stake.us"
    assert match.suggestions == []


def test_find_casino_handles_casing_and_punctuation() -> None:
    """'Mc Luck' or 'mcluck' should still match 'McLuck Casino'."""
    for q in ("McLuck", "mcluck", "Mc Luck"):
        match = find_casino(_sample_directory(), q)
        assert match.exact is not None, f"failed to match {q!r}"
        assert match.exact.name == "McLuck Casino"


def test_find_casino_returns_suggestions_when_no_exact_match() -> None:
    """An ambiguous query like 'pulsz' returns no single exact match (Bingo
    and Casino both contain it). The matcher reports both as suggestions."""
    match = find_casino(_sample_directory(), "Pulsz Sports")
    assert match.exact is None
    suggestion_names = {c.name for c in match.suggestions}
    assert "Pulsz Bingo" in suggestion_names
    assert "Pulsz Casino" in suggestion_names


def test_find_casino_returns_no_match_when_unknown() -> None:
    match = find_casino(_sample_directory(), "Totally Made Up Casino XYZ")
    assert match.exact is None
    assert match.suggestions == []


def test_merged_directory_dedupes_modo_and_myprize() -> None:
    """Regression: 'Modo.us' + 'Modo.us Casino' and 'MyPrize.US' + 'MyPrize.US
    Casino' should each collapse to one entry after canonical_key fix."""
    sources = [
        ("legalsportsreport_directory", "legalsportsreport"),
        ("covers_directory", "covers"),
        ("next_directory", "next"),
        ("deadspin_directory", "deadspin"),
        ("topsweepstakescasinos_directory", "topsweepstakescasinos"),
    ]
    per_source = [
        parse_directory(_markdown(fixture), source=src) for fixture, src in sources
    ]
    merged = merge_casinos(per_source)
    keys = [c.canonical_key for c in merged]
    assert keys.count("modo") <= 1
    assert keys.count("myprize") <= 1
    assert keys.count("sixty6") <= 1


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


# --- get_all_directory_casinos: aggregate across DIRECTORY_SOURCES ---


def _seed_all_sources_in_cache(cache: Cache) -> None:
    """Pre-populate the cache so we don't hit the network for these tests."""
    for source, url in DIRECTORY_SOURCES.items():
        fixture = {
            "legalsportsreport": "legalsportsreport_directory",
            "covers": "covers_directory",
            "next": "next_directory",
            "deadspin": "deadspin_directory",
            "topsweepstakescasinos": "topsweepstakescasinos_directory",
        }[source]
        markdown = json.loads((FIXTURES / f"{fixture}.json").read_text())["results"][0][
            "raw_content"
        ]
        cache.set(f"directory::{source}::{url}", markdown, ttl_seconds=3600)


async def test_get_all_directory_casinos_returns_merged_set(tmp_path: Path) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    _seed_all_sources_in_cache(cache)
    tavily = MagicMock()  # never called - everything is cached
    tavily.extract = MagicMock(side_effect=AssertionError("no fetch expected"))

    casinos, meta = await get_all_directory_casinos(
        cache=cache, tavily_client=tavily
    )

    # Single source already gave 33; merged across all 5 should be ≥80.
    assert len(casinos) >= 80
    assert meta["sources_total"] == len(DIRECTORY_SOURCES)
    assert meta["sources_failed"] == []
    assert meta["warning"] is None


async def test_get_all_directory_casinos_skips_failed_source_with_warning(
    tmp_path: Path,
) -> None:
    """One source down + no cache for it: rest of the merge still succeeds,
    meta.warning lists the failed source so clients can disclose the gap."""
    cache = Cache(db_path=tmp_path / "c.db")
    _seed_all_sources_in_cache(cache)
    # Wipe cache for one source so it must hit Tavily, then make Tavily fail
    # only when called for that URL.
    failing_url = DIRECTORY_SOURCES["covers"]
    # Re-seed everything except covers.
    cache = Cache(db_path=tmp_path / "c2.db")
    for source, url in DIRECTORY_SOURCES.items():
        if source == "covers":
            continue
        fixture_name = {
            "legalsportsreport": "legalsportsreport_directory",
            "next": "next_directory",
            "deadspin": "deadspin_directory",
            "topsweepstakescasinos": "topsweepstakescasinos_directory",
        }[source]
        markdown = json.loads((FIXTURES / f"{fixture_name}.json").read_text())[
            "results"
        ][0]["raw_content"]
        cache.set(f"directory::{source}::{url}", markdown, ttl_seconds=3600)

    tavily = MagicMock()
    tavily.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )
    casinos, meta = await get_all_directory_casinos(
        cache=cache, tavily_client=tavily
    )

    assert len(casinos) >= 60  # 4 sources still merged
    assert meta["sources_failed"] == ["covers"]
    assert meta["warning"] is not None
    assert "covers" in meta["warning"]


async def test_get_all_directory_casinos_raises_when_all_sources_fail(
    tmp_path: Path,
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")  # empty
    tavily = MagicMock()
    tavily.extract = MagicMock(
        return_value={"results": [], "failed_results": [{"error": "timeout"}]}
    )
    with pytest.raises(SourceError):
        await get_all_directory_casinos(cache=cache, tavily_client=tavily)


# --- search_web: Tavily /search wrapper ---


@pytest.fixture
def search_response() -> dict:
    return json.loads((FIXTURES / "search_sweepstakes_news.json").read_text())


def _tavily_search_returning(payload: dict) -> MagicMock:
    client = MagicMock()
    client.search = MagicMock(return_value=payload)
    return client


async def test_search_web_calls_tavily_with_news_topic_and_days(
    search_response: dict,
) -> None:
    client = _tavily_search_returning(search_response)
    await search_web(
        query="sweepstakes casino", days_back=7, tavily_client=client
    )
    client.search.assert_called_once()
    kwargs = client.search.call_args.kwargs
    assert kwargs["query"] == "sweepstakes casino"
    assert kwargs["days"] == 7
    assert kwargs["topic"] == "news"


async def test_search_web_returns_news_items(search_response: dict) -> None:
    client = _tavily_search_returning(search_response)
    items = await search_web(
        query="sweepstakes casino", days_back=7, tavily_client=client
    )
    assert len(items) >= 1
    first = items[0]
    assert first.title
    assert first.url.startswith("http")
    assert first.snippet
    # score is required and numeric
    assert isinstance(first.score, float)


async def test_search_web_returns_empty_list_when_no_results() -> None:
    client = _tavily_search_returning({"results": []})
    items = await search_web(
        query="x", days_back=7, tavily_client=client
    )
    assert items == []


async def test_search_web_raises_on_quota_or_auth_error() -> None:
    client = MagicMock()
    client.search = MagicMock(side_effect=Exception("quota exceeded"))
    with pytest.raises(SourceError):
        await search_web(
            query="x", days_back=7, tavily_client=client
        )


# --- get_recent_news_items: cache + search + stale-fallback ---


async def test_get_recent_news_items_caches_on_miss(
    tmp_path: Path, search_response: dict
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    client = _tavily_search_returning(search_response)

    items, meta = await get_recent_news_items(
        cache=cache, tavily_client=client, query="sweepstakes casino", days_back=7
    )

    assert len(items) >= 1
    assert meta["from_cache"] is False
    assert meta["warning"] is None
    client.search.assert_called_once()


async def test_get_recent_news_items_returns_cache_when_fresh(
    tmp_path: Path, search_response: dict
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    client = _tavily_search_returning(search_response)

    await get_recent_news_items(
        cache=cache, tavily_client=client, query="sweepstakes casino", days_back=7
    )
    client.search.reset_mock()
    items, meta = await get_recent_news_items(
        cache=cache, tavily_client=client, query="sweepstakes casino", days_back=7
    )

    assert len(items) >= 1
    assert meta["from_cache"] is True
    client.search.assert_not_called()


async def test_get_recent_news_items_caches_per_query_and_window(
    tmp_path: Path, search_response: dict
) -> None:
    """Different queries (or different time windows) must not share cache entries."""
    cache = Cache(db_path=tmp_path / "c.db")
    client = _tavily_search_returning(search_response)

    await get_recent_news_items(
        cache=cache, tavily_client=client, query="alpha", days_back=7
    )
    await get_recent_news_items(
        cache=cache, tavily_client=client, query="beta", days_back=7
    )
    await get_recent_news_items(
        cache=cache, tavily_client=client, query="alpha", days_back=14
    )
    assert client.search.call_count == 3


# --- merge_casinos: combine results from multiple sources, dedupe ---


def test_merge_casinos_dedupes_by_canonical_key() -> None:
    a = [
        Casino(name="Stake.us", states=[], url="https://a/stake"),
        Casino(name="McLuck", states=[], url="https://a/mcluck"),
    ]
    b = [
        Casino(name="Stake", states=[], url="https://b/stake"),
        Casino(name="McLuck Casino", states=[], url="https://b/mcluck"),
        Casino(name="Pulsz", states=[], url="https://b/pulsz"),
    ]
    merged = merge_casinos([a, b])
    keys = sorted(c.canonical_key for c in merged)
    assert keys == ["mcluck", "pulsz", "stake"]


def test_merge_casinos_picks_longest_name_as_display() -> None:
    """The longest name is usually the most informative ("McLuck Casino" beats "McLuck").
    We keep that as the displayed name to give the LLM a richer label."""
    casinos = [
        Casino(name="McLuck", states=[], url=None),
        Casino(name="McLuck Casino", states=[], url=None),
    ]
    merged = merge_casinos([casinos])
    assert len(merged) == 1
    assert merged[0].name == "McLuck Casino"


def test_merge_casinos_unions_states() -> None:
    a = [Casino(name="X", states=["TX"], url=None)]
    b = [Casino(name="X", states=["FL", "TX"], url=None)]
    merged = merge_casinos([a, b])
    assert sorted(merged[0].states) == ["FL", "TX"]


def test_merge_casinos_keeps_first_non_null_url() -> None:
    a = [Casino(name="X", states=[], url=None)]
    b = [Casino(name="X", states=[], url="https://b/x")]
    merged = merge_casinos([a, b])
    assert merged[0].url == "https://b/x"


async def test_get_recent_news_items_stale_fallback(
    tmp_path: Path, search_response: dict
) -> None:
    cache = Cache(db_path=tmp_path / "c.db")
    # Seed stale via real call first.
    seeded_client = _tavily_search_returning(search_response)
    await get_recent_news_items(
        cache=cache, tavily_client=seeded_client, query="alpha", days_back=7
    )
    # Force stale by writing entry with ttl=0.
    # (Easier: re-set the cache key with a 0-second TTL.)
    from sources import _news_cache_key

    cache.set(_news_cache_key("alpha", 7), cache.get(_news_cache_key("alpha", 7)).value, ttl_seconds=0)

    failing = MagicMock()
    failing.search = MagicMock(side_effect=Exception("quota exceeded"))
    items, meta = await get_recent_news_items(
        cache=cache, tavily_client=failing, query="alpha", days_back=7
    )
    assert len(items) >= 1
    assert meta["from_cache"] is True
    assert meta["warning"] and "stale" in meta["warning"].lower()
