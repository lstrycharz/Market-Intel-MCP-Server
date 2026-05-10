"""Record a Tavily /extract response to fixtures/ for offline tests.

Usage:
    .venv/bin/python scripts/record_fixture.py <url> <fixture_name>

Example:
    .venv/bin/python scripts/record_fixture.py \\
        https://www.legalsportsreport.com/sweepstakes-casinos/ \\
        legalsportsreport_directory
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from tavily import TavilyClient

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1

    url, fixture_name = sys.argv[1], sys.argv[2]

    load_dotenv()
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        print("ERROR: TAVILY_API_KEY not set. Copy .env.example to .env and fill it in.")
        return 1

    client = TavilyClient(api_key=api_key)
    print(f"Calling Tavily /extract for {url} ...")
    response = client.extract(urls=[url], extract_depth="advanced", format="markdown")

    FIXTURES_DIR.mkdir(exist_ok=True)
    out_path = FIXTURES_DIR / f"{fixture_name}.json"
    out_path.write_text(json.dumps(response, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
