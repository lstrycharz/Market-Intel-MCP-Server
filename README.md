# Market Intel MCP Server

**What it is, in one sentence:** a small server that gives AI assistants like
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
what MCP is to use it. You install the server on your own machine (or your
own cloud account), tell your AI tool how to find it, and that's it.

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

## How to set this up — what you'll need

There is no shared "free public" version. The server is open source and
designed to be run on your own machine, against your own free-tier API
account. This keeps it free for everyone and avoids any one person's quota
getting drained by others.

| | What | Why | Cost |
|---|---|---|---|
| 1 | **Python 3.13** (3.12 also works) | To run the server | Free |
| 2 | **A Tavily API key** | The server uses [Tavily](https://tavily.com) to fetch web pages and search the web. Sign up takes 30 seconds. | Free up to 1000 searches/month. Normal use is well under that with caching. |
| 3 | **Somewhere to run it** | If you only want to use it on your own machine with Claude Desktop, you don't need anything extra — it runs as a small local process. If you want to share it as a URL, you'll want a host. | Free. See "Two ways to run it" below. |
| 4 | **A Modal account** *(only if you choose the URL path)* | Free signup at [modal.com](https://modal.com). | Free tier covers this server easily. |

You do **not** need any other API keys or paid services.

---

## Setup, step by step

### Step 1 — Get the code

```bash
git clone https://github.com/lstrycharz/Market-Intel-MCP-Server.git
cd Market-Intel-MCP-Server
```

### Step 2 — Set up Python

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

### Step 4 — Pick how you want to run it

You have two paths. Most people want **Path A**.

---

## Path A — Run it on your own machine (recommended)

Use this if you mainly use Claude Desktop or Claude Code on the same
computer. The server runs as a local background process when Claude needs
it. No hosting, no public URL.

### Claude Desktop (newer versions)

1. Open Claude Desktop, click your profile icon, choose **Settings**.
2. Find **Connectors** in the sidebar (sometimes called "Integrations").
3. Click **Add custom connector**.
4. Choose the "stdio" / "command" option (UI varies by version).
5. **Command:** `/absolute/path/to/Market-Intel-MCP-Server/.venv/bin/python`
6. **Arguments:** `/absolute/path/to/Market-Intel-MCP-Server/mcp_server.py --transport stdio`

Save and restart Claude Desktop if prompted.

### Claude Desktop (older versions, no Connectors UI)

Open the config file (create it if it doesn't exist):

- **Mac:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

Paste this in. Use absolute paths to your installation. If you already have
other servers in the file, merge — don't overwrite.

```json
{
  "mcpServers": {
    "mktintel": {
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

Quit Claude Desktop completely (Cmd+Q on Mac) and reopen it.

### Claude Code (terminal)

Run the server in HTTP mode in one terminal:

```bash
.venv/bin/python mcp_server.py --transport http
```

Then in another terminal, register it:

```bash
claude mcp add --transport http mktintel http://127.0.0.1:8000/mcp
```

### How to confirm it's connected

In Claude, type `/mcp` (or look for a plug/tools icon in the message area).
You should see `mktintel` listed with 5 tools connected. Then ask one of the
example questions above.

---

## Path B — Deploy it as a public URL on Modal

Use this if you want to share it as a URL with multiple AI tools, give it to
a teammate, or use a cloud-hosted MCP client. Costs are still ~$0 with
[Modal](https://modal.com)'s free tier.

```bash
# Authenticate with Modal (one-time, opens a browser)
.venv/bin/modal token new

# Store your Tavily key as a Modal secret so it never appears in code
.venv/bin/modal secret create mktintelmcp-tavily TAVILY_API_KEY=$(grep '^TAVILY_API_KEY=' .env | cut -d= -f2-)

# Deploy
.venv/bin/modal deploy modal_app.py
```

You'll get back a public HTTPS URL like
`https://<your-user>--mktintelmcp-mcp-http.modal.run`. Use it anywhere a
remote MCP server URL is accepted.

> **Heads-up about quota.** Whoever calls your URL spends *your* Tavily
> credits and Modal compute. The cache absorbs most repeat calls, but a
> popular launch or a bad actor can exhaust your free tier in a day. Set a
> Modal spend alert and watch your Tavily dashboard if you publish the URL
> widely. To stop the deployed instance later, run `modal app stop mktintelmcp`.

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

**`get_casino_promotions` says it doesn't recognize my casino.**
The directory has 100+ casinos but isn't exhaustive. The tool returns
fuzzy-matched suggestions when it can't find an exact match; pick the
closest one, or call `list_sweeps_casinos` to browse.

**Results show `warning: data is N hours old, source unavailable`.**
A data source is down. The cache fallback kept the tool working rather
than erroring. Retry later for fresh data.

**Results show `warning: search quota exceeded`.**
Your Tavily free tier is used up for the month. The tool keeps working
with cached data; new queries return stale results until the next monthly
reset, or until you upgrade Tavily.

## License

MIT. Use it however you like.

## Credits

Built with [Tavily](https://tavily.com), [Modal](https://modal.com), and the
official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk).
