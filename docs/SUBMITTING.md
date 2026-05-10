# Submitting Market Intel MCP Server to public MCP registries

Below are the major MCP registries / lists where this project can be listed
for visibility. They split into two groups based on whether they require a
live, hosted URL.

## Group A — repo-link lists (no live URL needed)

These are curated GitHub README directories. They link to your repo and
expect users to deploy their own copy. Perfect fit since this project's
README is set up for self-hosting.

### awesome-mcp-servers (most active community list)

Repo: https://github.com/punkpeye/awesome-mcp-servers

**Steps:**

1. Fork the repo on GitHub.
2. Find the right section in `README.md`. Best candidates:
   - `### 🔍 Research and Data` — fits this project (scraping + search)
   - `### 🎮 Gaming` — only if a gaming category exists when you check
3. Add an alphabetically-sorted entry following the existing format. Example:

   ```markdown
   - [lstrycharz/Market-Intel-MCP-Server](https://github.com/lstrycharz/Market-Intel-MCP-Server) 🐍 - Market intelligence for US sweepstakes casinos: 100+ casino directory, state legality, current promos, recent regulatory news, and side-by-side comparisons. Self-host with a free Tavily key.
   ```

   Common icons used in that repo:
   - 🐍 = Python
   - 🏠 = self-hosted (use this — there's no shared public URL)
   - ☁️ = cloud-hosted (skip — only relevant if you're running a public URL)

4. Open the PR with a short description: "Add Market-Intel-MCP-Server — a
   self-hosted MCP server for sweepstakes casino market intel."

### Glama / mcpservers.org / similar GitHub-based lists

Same pattern: fork, add an entry, PR. Search GitHub for "awesome mcp" and
contribute to ones whose curation policy allows self-hosted servers.

---

## Group B — live-server registries (require a hosted URL)

Skip these unless you're keeping a public Modal deployment running. They
index live instances and surface their tool list — they need to be able to
hit the URL.

If you do choose to publish a public URL (Path B in the README), come back to
this section. **Be aware that anyone calling your URL spends your Tavily
quota and Modal compute.** Set spend alerts before listing.

### Smithery

URL: https://smithery.ai

On-site submission flow. Connect with GitHub, point at the repo + live URL,
follow prompts.

### MCP.so

URL: https://mcp.so

Community registry. Submission flow on-site.

### Anthropic MCP Registry

URL: https://modelcontextprotocol.io

Official registry. Favors servers with public source, documented tool
descriptions (we have these), and a working live deployment.

---

## Recommended order

If you're not running a public URL: just submit to **awesome-mcp-servers**.
That's enough for portfolio / discoverability and avoids the cost
exposure.

If you decide to host a public URL later: do that, set Modal spend alerts,
then submit to Smithery → MCP.so → Anthropic Registry in that order.
