"""Domain models for the MCP server."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Trailing tokens that change casino spelling across sources but not identity.
# Order matters: longer suffixes first ("casinos" before "casino").
_NAME_NOISE_SUFFIXES = (
    "casinos",
    "casino",
)
# TLD-style suffixes some brands include in their name.
_NAME_TLD_SUFFIXES = (".us", ".com", ".net", ".io", ".eu")


def _canonical_name(name: str) -> str:
    """Collapse a casino name into a stable identity key.

    Lowercases, strips a trailing TLD ("Stake.us" -> "stake"), drops trailing
    "casino"/"casinos", removes all non-alphanumeric characters so that
    "Mega Bonanza" and "MegaBonanza" land on the same key.
    """
    cleaned = name.strip().lower()
    for tld in _NAME_TLD_SUFFIXES:
        if cleaned.endswith(tld):
            cleaned = cleaned[: -len(tld)]
            break
    cleaned = re.sub(r"[^a-z0-9]+", "", cleaned)
    for suffix in _NAME_NOISE_SUFFIXES:
        if cleaned.endswith(suffix) and len(cleaned) > len(suffix):
            cleaned = cleaned[: -len(suffix)]
            break
    return cleaned


@dataclass(frozen=True)
class Casino:
    name: str
    states: list[str]
    url: str | None

    @property
    def normalized_name(self) -> str:
        return self.name.strip().lower()

    @property
    def canonical_key(self) -> str:
        return _canonical_name(self.name)

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "states": self.states, "url": self.url}


@dataclass(frozen=True)
class NewsItem:
    title: str
    url: str
    snippet: str
    published_date: str | None
    score: float

    def to_dict(self) -> dict[str, object]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "published_date": self.published_date,
            "score": self.score,
        }
