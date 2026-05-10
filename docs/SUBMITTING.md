# Submitting MktIntelMCP to public MCP registries

Once this repo is pushed to GitHub, the registries below are the highest-leverage
places to list the server for visibility. None of them require a binary —
they're directory listings that point at the GitHub repo and the live URL.

## Prerequisites

- This repo pushed to GitHub at a public URL (e.g.
  `https://github.com/<your-user>/MktIntelMCP`)
- The live deployment URL (already running at
  `https://lstrycharz--mktintelmcp-mcp-http.modal.run/mcp`)
- A short one-line description (~120 chars) that fits the registry format:

  > **Market intelligence for US sweepstakes casinos: 100+ casino directory,
  > state legality, current promos, recent regulatory news, and comparisons.**

## Pushing the repo to GitHub (one-time)

```bash
# Create a new GitHub repo via the web UI (https://github.com/new) named
# MktIntelMCP. Don't initialize it with README/LICENSE — we already have those.

# Then add the remote and push:
git remote add origin https://github.com/<your-user>/MktIntelMCP.git
git branch -M main
git push -u origin main
```

## Registry 1: awesome-mcp-servers (most active community list)

Repo: https://github.com/punkpeye/awesome-mcp-servers

This is a curated README list. Submit via Pull Request.

**Steps:**

1. Fork the repo.
2. Find the right section in `README.md`. Likely candidates:
   - `### 🔍 Research and Data` — best fit, mixes scraping + search tools
   - `### 🎮 Gaming` — only if a gaming category exists when you check
3. Add an alphabetically-sorted entry following the existing format. Example:

   ```markdown
   - [<your-user>/MktIntelMCP](https://github.com/<your-user>/MktIntelMCP) 🌐 ☁️ - Market intelligence for US sweepstakes casinos: 100+ casino directory, state legality, current promos, recent regulatory news, and comparisons.
   ```

   Icons used in that repo:
   - 🌐 = remote/HTTP server
   - ☁️ = cloud-hosted (we run on Modal)
   - 🐍 = Python implementation (also valid)

4. Open the PR with a short description: "Add MktIntelMCP - sweepstakes
   casino market intelligence MCP server. Live at <URL>."

## Registry 2: Smithery (proper MCP server registry)

URL: https://smithery.ai

Smithery has a submission flow on the site. Connect with GitHub, point at the
repo, and follow their prompts. They auto-extract the tool list from the
running server.

Required:
- Public repo
- Live MCP endpoint
- README (already have)
- LICENSE (already have)

## Registry 3: MCP.so

URL: https://mcp.so

Community registry. Submission flow on-site. Same inputs as Smithery.

## Registry 4: Anthropic MCP Registry

URL: https://modelcontextprotocol.io (look under "Servers" or "Registry"
links — Anthropic launched an official registry in late 2025)

Follow the on-site submission flow. They favor servers with:
- Public source
- Documented tool descriptions (we have these)
- Working live deployment

## Order to submit

Recommend doing them in this order:

1. **awesome-mcp-servers PR** — opens fastest, drives most early traffic
2. **Smithery** — gives a proper registry presence with stats
3. **MCP.so** — additional discoverability
4. **Anthropic MCP Registry** — official, slowest-moving but most authoritative

## After listing

- Watch for issues / PRs on the GitHub repo. The most common request will
  be to add another data source or another casino. Easy contributions
  to merge.
- If a Tavily quota issue ever shows up live (`warning: stale data,
  search quota exceeded`), upgrade the free tier or rotate the key.
