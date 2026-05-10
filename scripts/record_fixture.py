"""Record a Tavily response to fixtures/ for offline tests.

Two modes:

  Extract a single URL (Tier-1 directory scrape):
      .venv/bin/python scripts/record_fixture.py extract <url> <fixture_name>

  Search the web (Tier-2):
      .venv/bin/python scripts/record_fixture.py search "<query>" <fixture_name> [days]

Examples:
      .venv/bin/python scripts/record_fixture.py extract \\
          https://www.legalsportsreport.com/sweepstakes-casinos/ \\
          legalsportsreport_directory

      .venv/bin/python scripts/record_fixture.py search \\
          "sweepstakes casino news" search_news 7
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from tavily import TavilyClient

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


def _save(name: str, payload: dict) -> Path:
    FIXTURES_DIR.mkdir(exist_ok=True)
    out = FIXTURES_DIR / f"{name}.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def _record_extract(client: TavilyClient, url: str, name: str) -> Path:
    print(f"Calling Tavily /extract for {url} ...")
    payload = client.extract(urls=[url], extract_depth="advanced", format="markdown")
    return _save(name, payload)


def _record_search(client: TavilyClient, query: str, name: str, days: int) -> Path:
    print(f"Calling Tavily /search for {query!r} (days={days}) ...")
    payload = client.search(
        query=query,
        days=days,
        max_results=10,
        topic="news",
        include_raw_content=False,
    )
    return _save(name, payload)


def main() -> int:
    load_dotenv()
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        print("ERROR: TAVILY_API_KEY not set. Copy .env.example to .env and fill it in.")
        return 1

    client = TavilyClient(api_key=api_key)

    args = sys.argv[1:]
    if len(args) >= 3 and args[0] == "extract":
        out = _record_extract(client, url=args[1], name=args[2])
    elif len(args) >= 3 and args[0] == "search":
        days = int(args[3]) if len(args) >= 4 else 7
        out = _record_search(client, query=args[1], name=args[2], days=days)
    else:
        print(__doc__)
        return 1

    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
