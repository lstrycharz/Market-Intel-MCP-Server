"""SQLite-backed key-value cache with TTL and stale-fallback semantics.

Tools call `get()` first. If the entry is fresh, they use it. If it's stale,
they try to refresh from the source; on source failure they fall back to the
stale value with a warning. Missing keys return None.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CacheEntry:
    value: str
    age_seconds: float
    is_fresh: bool


class Cache:
    """Thin wrapper over a single SQLite table.

    The table is opened (and created if needed) on first use. Each `get`/`set`
    call opens a short-lived connection so the cache is safe to share across
    async tasks without holding a long-lived connection.
    """

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    fetched_at REAL NOT NULL,
                    ttl_seconds INTEGER NOT NULL
                )
                """
            )

    def get(self, key: str) -> CacheEntry | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value, fetched_at, ttl_seconds FROM cache WHERE key = ?",
                (key,),
            ).fetchone()

        if row is None:
            return None

        value, fetched_at, ttl_seconds = row
        age = time.time() - fetched_at
        return CacheEntry(value=value, age_seconds=age, is_fresh=age < ttl_seconds)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO cache (key, value, fetched_at, ttl_seconds)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    fetched_at = excluded.fetched_at,
                    ttl_seconds = excluded.ttl_seconds
                """,
                (key, value, time.time(), ttl_seconds),
            )
