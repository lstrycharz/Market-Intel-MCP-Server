import time
from pathlib import Path

import pytest

from cache import Cache


@pytest.fixture
def cache(tmp_path: Path) -> Cache:
    return Cache(db_path=tmp_path / "test_cache.db")


def test_get_returns_none_for_missing_key(cache: Cache) -> None:
    assert cache.get("missing") is None


def test_set_then_get_returns_value_and_age(cache: Cache) -> None:
    cache.set("k", "v", ttl_seconds=60)
    entry = cache.get("k")
    assert entry is not None
    assert entry.value == "v"
    assert entry.age_seconds < 2
    assert entry.is_fresh is True


def test_get_returns_stale_entry_when_past_ttl(cache: Cache) -> None:
    cache.set("k", "v", ttl_seconds=1)
    time.sleep(1.1)
    entry = cache.get("k")
    assert entry is not None
    assert entry.value == "v"
    assert entry.is_fresh is False
    assert entry.age_seconds >= 1


def test_set_overwrites_previous_value(cache: Cache) -> None:
    cache.set("k", "first", ttl_seconds=60)
    cache.set("k", "second", ttl_seconds=60)
    entry = cache.get("k")
    assert entry is not None
    assert entry.value == "second"


def test_cache_persists_across_instances(tmp_path: Path) -> None:
    db_path = tmp_path / "shared.db"
    Cache(db_path=db_path).set("k", "v", ttl_seconds=60)

    entry = Cache(db_path=db_path).get("k")
    assert entry is not None
    assert entry.value == "v"
