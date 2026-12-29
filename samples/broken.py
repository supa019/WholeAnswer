"""Run with python -m samples.broken from the project folder."""

from mcp.server import MCPServer

from samples.data import RECORDS, BuriedPage, CountedPage, Page

server = MCPServer("Missing or unclear warnings")


@server.tool()
def list_silent(limit: int = 20) -> Page:
    """List records up to the requested limit."""
    return {"items": RECORDS[:limit]}


@server.tool()
def list_by_offset(offset: int = 0) -> Page:
    """List records starting at a zero-based offset."""
    return {"items": RECORDS[offset : offset + 20]}


@server.tool()
def list_known_count() -> Page:
    """List records without a total or paging controls."""
    return {"items": RECORDS[:20]}


@server.tool()
def list_total_only() -> CountedPage:
    """List records and give a total without an explicit warning."""
    return {"items": RECORDS[:20], "total": len(RECORDS)}


@server.tool()
def list_buried() -> BuriedPage:
    """List records with paging information hidden in metadata."""
    return {
        "items": RECORDS[:20],
        "metadata": {
            "pagination": {"total": len(RECORDS), "warning": "Incomplete list."}
        },
    }


if __name__ == "__main__":
    server.run(transport="stdio")
