"""Read-only MCP stdio tools for a local TraceMind operator."""

import httpx
from mcp.server.fastmcp import FastMCP

from investigation.graph import retrieve

mcp = FastMCP("TraceMind")


@mcp.tool()
def lookup_runbook(symptoms: str) -> dict:
    """Find a troubleshooting checklist using observed service symptoms."""
    return retrieve(symptoms[:500])


@mcp.tool()
def open_incidents() -> dict:
    """Return up to ten open incidents from the local API."""
    with httpx.Client(trust_env=False, timeout=5) as client:
        return (
            client.get("http://127.0.0.1:8010/api/v1/incidents?status=OPEN")
            .raise_for_status()
            .json()
        )


if __name__ == "__main__":
    mcp.run(transport="stdio")
