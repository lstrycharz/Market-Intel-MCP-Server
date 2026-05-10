"""Modal deployment wrapper for the MktIntelMCP HTTP server.

Local dev (live reload):
    modal serve modal_app.py

Production deploy (stable HTTPS URL):
    modal deploy modal_app.py

Prerequisites (one-time):
    modal token new
    modal secret create mktintelmcp-tavily TAVILY_API_KEY=<your-key>
"""

from __future__ import annotations

import modal

image = (
    modal.Image.debian_slim(python_version="3.13")
    .pip_install_from_requirements("requirements.txt")
    .add_local_python_source("mcp_server", "sources", "cache", "models")
    # Static markdown resources live next to mcp_server.py in the container so
    # `Path(__file__).parent / "resources"` resolves the same locally and on
    # Modal. add_local_python_source places mcp_server.py at /root/mcp_server.py.
    .add_local_dir("./resources", remote_path="/root/resources")
)

# Persistent SQLite cache across container restarts.
cache_volume = modal.Volume.from_name("mktintelmcp-cache", create_if_missing=True)

# Tavily API key, injected as an env var inside the container.
tavily_secret = modal.Secret.from_name("mktintelmcp-tavily")

app = modal.App("mktintelmcp", image=image)


@app.function(
    volumes={"/data": cache_volume},
    secrets=[tavily_secret],
    timeout=120,
)
@modal.asgi_app()
def mcp_http():
    """Expose the FastMCP streamable-HTTP transport as an ASGI app."""
    import os

    # Cache lives on the Modal Volume so it survives container churn.
    os.environ["CACHE_DB_PATH"] = "/data/cache.db"

    # Imported here so module-level load_dotenv runs after env is configured.
    from mcp_server import get_app

    return get_app().streamable_http_app()
