# MktIntelMCP — Sweepstakes Casino Market Intelligence MCP Server

An [MCP](https://modelcontextprotocol.io) server that gives any AI agent
expert knowledge of the US sweepstakes casino market: which casinos exist,
which states they operate in, current promotions, recent regulatory news,
and side-by-side comparisons. Free, public, no API key required to use it.

**Public URL:** `https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp`

## What it does

5 tools:

- **`list_sweeps_casinos(state?)`** — the merged list of 100+ active US
  sweepstakes casinos, deduplicated across 5 source directories.
- **`check_state_availability(state)`** — current legality of sweepstakes
  casinos in a US state, with citations to recent coverage.
- **`get_casino_promotions(casino_name)`** — current sign-up bonuses and
  promos for a specific casino. Fuzzy-matches the name and suggests
  alternatives if it doesn't recognize one.
- **`compare_casinos(casino_a, casino_b)`** — recent web coverage for two
  casinos, side by side.
- **`get_recent_news(query, days_back?)`** — recent iGaming news scoped
  to the sweepstakes-casino domain.

3 reference resources (markdown documents the agent can read):

- US state regulatory status
- Sweepstakes mechanics glossary (Gold Coins, Sweeps Coins, AMOE, etc.)
- Player archetypes

## Quick start — connect to Claude in 30 seconds

### Claude Code (CLI)

```bash
claude mcp add --transport http mktintel https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp
```

Then start a new Claude Code session and try:

> *"Use mktintel to list current US sweepstakes casinos. How many are there?"*

### Claude Desktop (modern versions with Connectors)

1. Open **Claude Desktop → Settings → Connectors**.
2. Click **Add custom connector**.
3. **Name:** `mktintel`
4. **URL:** `https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp`
5. Save and restart Claude Desktop if asked.

### Claude Desktop (older versions, config-file based)

Edit `~/Library/Application Support/Claude/claude_desktop_config.json`
(macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows). If
the file doesn't exist, create it. If it has other MCP servers, merge
rather than overwrite.

```json
{
  "mcpServers": {
    "mktintel": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp"
      ]
    }
  }
}
```

Fully quit Claude Desktop (Cmd+Q on macOS) and reopen.

### Cursor

Open **Settings → MCP** and add a new server with the URL above.

## Example prompts

> *"Which sweepstakes casinos can a player in Texas use right now? Check the
> legal status while you're at it."*

> *"Compare Stake.us and McLuck Casino — recent reviews and regulatory
> coverage."*

> *"What promos are running at Wow Vegas this week?"*

> *"Has Iowa or Oklahoma passed any sweepstakes legislation in the last 30
> days?"*

## Run it locally instead

Useful if you want to modify it or avoid the deployed instance.

**Prerequisites:**
- Python 3.13 (3.12 also works)
- A free [Tavily API key](https://tavily.com) (1000 searches/month)

```bash
git clone <this-repo>
cd MktIntelMCP

# Python 3.13 venv
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Configure
cp .env.example .env
# Open .env and paste your TAVILY_API_KEY

# Run for Claude Desktop (stdio transport)
.venv/bin/python mcp_server.py --transport stdio

# Or run as HTTP (for testing)
.venv/bin/python mcp_server.py --transport http
```

For local Claude Desktop, point at the stdio binary:

```json
{
  "mcpServers": {
    "mktintel-local": {
      "command": "/absolute/path/to/MktIntelMCP/.venv/bin/python",
      "args": ["/absolute/path/to/MktIntelMCP/mcp_server.py", "--transport", "stdio"]
    }
  }
}
```

## How it works under the hood

- **Data sources.** 5 public sweepstakes-casino directories
  (legalsportsreport.com, covers.com, next.io, deadspin.com,
  topsweepstakescasinos.eu.com) extracted via the Tavily `/extract`
  endpoint and merged with canonical-name deduplication.
- **Web search.** Tavily `/search` for legality, promotions, news, and
  reviews. Different cache TTLs per data type (legality 24h, promos 6h,
  reviews 7d, news 1h).
- **Cache.** SQLite. Persists across container restarts on a Modal
  Volume. If a source goes down, stale cache is returned with a clearly
  marked warning instead of an error.
- **Deployment.** Modal serverless ASGI app. Scales to zero when idle.
  Stateless HTTP MCP transport so requests can land on any container.

See `mcp_server.py` and `sources.py` for the surface. Each module is
small and intentionally readable end to end.

## Run the tests

```bash
.venv/bin/pytest
```

68 tests, all offline (using recorded Tavily fixtures in `fixtures/`).
TDD: every behavior has a test.

## Troubleshooting

**"I added the server but Claude doesn't see any tools."**
Fully restart the client. Closing the window isn't enough on macOS —
use Cmd+Q.

**"Tools are listed but calls time out."**
The first call after the Modal container has scaled to zero takes
1–2s to wake up. Subsequent calls are fast.

**"`get_casino_promotions` says it doesn't recognize my casino."**
The directory has 100+ casinos but isn't exhaustive. The tool returns
fuzzy-matched suggestions; pick one that looks closest, or call
`list_sweeps_casinos` first to browse.

**"Results say `warning: data is N hours old, source unavailable`."**
A directory source is down. The cache fallback kept the tool working
rather than 5xx-ing. Retry later for fresh data.

## License

MIT. Use it however you like.

## Credits

Built as part of an iGaming domain skill-building project. Sources are
public sweepstakes-casino directory pages, accessed via
[Tavily](https://tavily.com) and deployed on [Modal](https://modal.com).
