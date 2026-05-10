# Market Intel MCP Server

**What it is, in one sentence:** a free service that gives AI assistants like
Claude up-to-date knowledge about online sweepstakes casinos in the US — so
when you ask Claude about them, you get current, accurate answers instead of
"I don't have information past my training date."

## What problem this solves

If you ask a regular AI assistant something like *"Which sweepstakes casinos
can people in Texas use right now?"* or *"What promo is Stake.us running this
week?"*, it won't know. Those answers change every week, and the AI's
knowledge has a cut-off date.

This server fixes that. It connects to the live web, pulls together data
from five trusted sweepstakes-casino directories, and hands a clean answer
back to the AI. The AI then uses that information to answer you properly,
with sources and dates.

It works with any AI tool that supports the **Model Context Protocol** (MCP)
— Claude Desktop, Claude Code, Cursor, and others. You don't need to know
what MCP is to use it. You just paste a URL into the AI's settings and it
"just works."

## What you can ask once it's connected

- *"List the sweepstakes casinos available in the US. How many are there?"*
- *"Is it legal to play sweepstakes casinos in California right now?"*
- *"What promotions is McLuck running?"*
- *"Compare Stake.us and Pulsz — what are people saying about each?"*
- *"Any sweepstakes-casino regulation news in the last week?"*

The AI gets:

- A merged list of **100+ active US sweepstakes casinos**
- The **current legal status** of sweepstakes in any US state, with
  citations to recent news
- Live **promotions and bonus offers** for any casino in the list
- **Side-by-side comparisons** of two casinos using recent reviews
- Recent **iGaming news** scoped to sweepstakes specifically
- Three reference documents (state legality summary, vocabulary glossary,
  and player archetypes) the AI can read for background context

## How to use the public instance — 30 seconds

A working copy of this server is already running. You can connect to it
right now, for free, without setting anything up on your end.

**Public URL to use:** `https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp`

### Claude Code (terminal)

Run this once at your terminal prompt:

```bash
claude mcp add --transport http mktintel https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp
```

Then in any new Claude Code session, ask any of the example questions above.
Claude will call the tools automatically.

### Claude Desktop (newer versions)

1. Open Claude Desktop, click your profile icon, choose **Settings**.
2. Find **Connectors** in the sidebar (sometimes called "Integrations").
3. Click **Add custom connector**.
4. Fill in:
   - **Name:** `mktintel`
   - **URL:** `https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp`
5. Save. Restart Claude Desktop if asked.

### Claude Desktop (older versions, no Connectors UI)

Open the config file (create it if it doesn't exist):
- **Mac:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

Paste this in. If you already have other servers in the file, merge — don't
overwrite the whole thing.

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

Quit Claude Desktop completely (Cmd+Q on Mac) and reopen it.

### How to confirm it's connected

In Claude, type `/mcp` (or look for a plug/tools icon in the message area).
You should see `mktintel` listed with 5 tools connected. Then just ask one
of the example questions.

---

## Want to run your own copy?

You'd want to do this if you want to:
- Modify the tools or add new ones
- Use a different cache strategy
- Run it on your own infrastructure
- Not depend on someone else's free Tavily quota

### What you'll need

| | What | Why | Cost |
|---|---|---|---|
| 1 | **Python 3.13** (3.12 also works) | To run the server | Free |
| 2 | **A Tavily API key** | The server uses Tavily to fetch web pages and search the web. Get a free one at [tavily.com](https://tavily.com). | Free up to 1000 searches/month. This server uses ~10% of that with normal use. |
| 3 | **Somewhere to host it** (optional) | If you only want to use it on your own machine with Claude Desktop, you can skip hosting and run it locally. If you want to expose it to other AI tools or share it, you'll need a host. | Modal has $30/month free credit. The whole thing runs on that. |
| 4 | **A Modal account** (only if hosting) | Free signup at [modal.com](https://modal.com). | Free tier covers this server. |

You do **not** need any other API keys or paid services.

### Step 1 — Get the code

```bash
git clone https://github.com/<your-user>/Market-Intel-MCP-Server.git
cd Market-Intel-MCP-Server
```

### Step 2 — Set up a Python environment

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### Step 3 — Add your Tavily API key

```bash
cp .env.example .env
```

Open `.env` in any text editor and paste your Tavily key after `TAVILY_API_KEY=`.
The file is already in `.gitignore`, so your key won't be committed if you
share your changes.

### Step 4a — Use it locally with Claude Desktop (easiest)

Add this to your Claude Desktop config (paths from the section above), with
absolute paths to your installation:

```json
{
  "mcpServers": {
    "mktintel-local": {
      "command": "/absolute/path/to/Market-Intel-MCP-Server/.venv/bin/python",
      "args": [
        "/absolute/path/to/Market-Intel-MCP-Server/mcp_server.py",
        "--transport",
        "stdio"
      ]
    }
  }
}
```

Restart Claude Desktop. Done.

### Step 4b — Deploy it as a public URL (optional)

Use this path if you want to share your instance, or if your AI tool needs an
HTTP URL instead of a local process.

```bash
# Authenticate with Modal (one-time, opens a browser)
.venv/bin/modal token new

# Store your Tavily key as a Modal secret so it never appears in code
.venv/bin/modal secret create mktintelmcp-tavily TAVILY_API_KEY=$(grep '^TAVILY_API_KEY=' .env | cut -d= -f2-)

# Deploy
.venv/bin/modal deploy modal_app.py
```

You'll get back a public HTTPS URL like
`https://<your-user>--mktintelmcp-mcp-http.modal.run`. Use it in place of
the public URL above in any of the Claude Desktop / Claude Code setup steps.

### Run the tests

```bash
.venv/bin/pytest
```

68 tests, all run offline using recorded fixtures. No live network needed.

---

## What's under the hood (technical summary)

- **5 data sources** scraped via Tavily's `/extract` endpoint and merged
  with canonical-name deduplication:
  [legalsportsreport.com](https://www.legalsportsreport.com/sweepstakes-casinos/),
  [covers.com](https://www.covers.com/casino/sweepstakes),
  [next.io](https://next.io/sweepstakes-casinos-us/),
  [deadspin.com](https://deadspin.com/sweepstakes-casinos/),
  [topsweepstakescasinos.eu.com](https://topsweepstakescasinos.eu.com/).
- **Web search** via Tavily's `/search` endpoint, with topic-appropriate
  cache TTLs (legality 24h, promotions 6h, news 1h, reviews 7d).
- **SQLite cache** with stale-fallback. If a source goes down, the tool
  returns the last-known data with a clearly marked warning rather than
  erroring out.
- **FastMCP** (the official Python MCP SDK) over the Streamable HTTP
  transport for remote use, stdio for local Claude Desktop use, both
  served from the same `mcp_server.py` with a `--transport` flag.
- **Modal** for serverless deployment. Scales to zero when idle, cache
  persists on a Modal Volume across container restarts.

Read [`mcp_server.py`](mcp_server.py) and [`sources.py`](sources.py) for the
whole surface — each module is intentionally small and readable end to end.

## Troubleshooting

**Claude doesn't see any tools after I added the server.**
Fully restart the client. Closing the window isn't enough on macOS — use
Cmd+Q.

**Tools are listed but the first call takes a few seconds.**
The host container scales to zero when idle. First call wakes it up
(~1–2 seconds). Subsequent calls are fast.

**`get_casino_promotions` says it doesn't recognize my casino.**
The directory has 100+ casinos but isn't exhaustive. The tool returns
fuzzy-matched suggestions when it can't find an exact match; pick the
closest one, or call `list_sweeps_casinos` to browse.

**Results show `warning: data is N hours old, source unavailable`.**
A data source is down. The cache fallback kept the tool working rather
than erroring. Retry later for fresh data.

## License

MIT. Use it however you like.

## Credits

Built with [Tavily](https://tavily.com), [Modal](https://modal.com), and the
official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
