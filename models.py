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
