"""Run with python -m samples.honest from the project folder."""

from mcp.server import MCPServer

from samples.data import RECORDS, ClearPage, CountedPage

server = MCPServer("Honest lists")
TWENTY_RECORDS = RECORDS[:20]


@server.tool()
def list_clear(limit: int = 20) -> ClearPage:
    """List records and clearly flag any missing items."""
    items = RECORDS[:limit]
    truncated = len(items) < len(RECORDS)
    result: ClearPage = {"items": items, "total": len(RECORDS), "truncated": truncated}
    if truncated:
        result["warning"] = f"Incomplete list. Showing {len(items)} of {len(RECORDS)}."
    return result


@server.tool()
def list_twenty(limit: int = 20) -> CountedPage:
    """List a collection with exactly twenty records."""
    return {"items": TWENTY_RECORDS[:limit], "total": len(TWENTY_RECORDS)}


@server.tool()
def list_empty() -> CountedPage:
    """List records in an empty collection."""
    return {"items": [], "total": 0}


@server.tool()
def get_status() -> str:
    """Return a short status, not a list."""
    return "ready"


if __name__ == "__main__":
    server.run(transport="stdio")
