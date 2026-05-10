"""Domain models for the MCP server."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Casino:
    name: str
    states: list[str]
    url: str | None

    @property
    def normalized_name(self) -> str:
        return self.name.strip().lower()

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
