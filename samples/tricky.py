"""Run with python -m samples.tricky from the project folder."""

import asyncio
from itertools import count

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from samples.data import RECORDS, CountedPage, Page, Record

server = MCPServer("Uncertain results")
changes = count()


@server.tool()
def list_capped(limit: int = 20) -> Page:
    """List records up to the requested limit."""
    return {"items": RECORDS[: min(limit, 20)]}


@server.tool()
def list_repeated(offset: int = 0) -> Page:
    """List records starting at an offset."""
    # Deliberate bug. Every offset returns the first page.
    return {"items": RECORDS[:20]}


@server.tool()
def list_changing(limit: int = 20) -> Page:
    """List records from a collection that changes between calls."""
    # Replace one record every time, even when the count stays the same.
    new_id = len(RECORDS) + next(changes) + 1
    current: list[Record] = [{"id": new_id, "name": "Replacement"}, *RECORDS[1:]]
    return {"items": current[:limit]}


@server.tool()
def list_error() -> Page:
    """List records from an unavailable source."""
    raise ToolError("Sample source unavailable.")


@server.tool()
async def list_slow() -> CountedPage:
    """List records after a delay longer than the sample timeout."""
    await asyncio.sleep(3)
    return {"items": RECORDS, "total": len(RECORDS)}


@server.tool(annotations=ToolAnnotations(read_only_hint=True))
def list_unapproved() -> Page:
    """List records from a tool deliberately left out of the approval list."""
    return {"items": RECORDS}


if __name__ == "__main__":
    server.run(transport="stdio")
