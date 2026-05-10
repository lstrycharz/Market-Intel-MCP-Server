"""Domain models for the MCP server."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Trailing word-tokens that change casino spelling across sources but not
# identity. Stripped from the lowercased name before TLD removal so we can
# resolve cases like "Modo.us Casino" → "modo".
# Longer tokens first so "social casino" is tried before "casino".
_NAME_TRAILING_WORDS = (
    "social casino",
    "casinos",
    "casino",
)

# TLD-style suffixes some brands include in their name.
_NAME_TLD_SUFFIXES = (".us", ".com", ".net", ".io", ".eu")


def _strip_trailing_words(text: str) -> str:
    """Iteratively strip noise word-tokens from the end of ``text``.

    Iteration matters: "Sixty6 Social Casino" → strip "social casino" → "sixty6"
    in one pass. "Sixty6 Casino" → strip "casino" → "sixty6" in one pass.
    """
    changed = True
    while changed:
        changed = False
        for token in _NAME_TRAILING_WORDS:
            if text.endswith(" " + token):
                text = text[: -(len(token) + 1)].rstrip()
                changed = True
                break
    return text


def _canonical_name(name: str) -> str:
    """Collapse a casino name into a stable identity key.

    Pipeline:
    1. Lowercase + trim.
    2. Strip trailing word-tokens like "casino" or "social casino" (so
       "Modo.us Casino" becomes "modo.us" before TLD removal).
    3. Strip TLD suffix if present ("Stake.us" → "stake").
    4. Remove all non-alphanumeric characters so "Mega Bonanza" and
       "MegaBonanza" collapse onto the same key.
    5. Strip any remaining "casino"/"casinos" suffix from the alphanumeric
       form (catches "CrownCoinsCasino" → "crowncoins").
    """
    cleaned = name.strip().lower()
    cleaned = _strip_trailing_words(cleaned)

    for tld in _NAME_TLD_SUFFIXES:
        if cleaned.endswith(tld):
            cleaned = cleaned[: -len(tld)]
            break

    cleaned = re.sub(r"[^a-z0-9]+", "", cleaned)

    for suffix in ("casinos", "casino"):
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
