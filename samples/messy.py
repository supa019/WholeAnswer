"""Everyday server habits that the first 15 samples did not cover.

Run with python -m samples.messy from the project folder.
"""

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent

from samples.data import RECORDS, CamelPage, CountedPage, Page

server = MCPServer("Messy but common")


@server.tool()
def list_wrong_total(limit: int = 20) -> CountedPage:
    """List records but report the page length as the total."""
    items = RECORDS[:limit]
    return {"items": items, "total": len(items)}


@server.tool()
def list_own_total() -> CountedPage:
    """Report the page length as the total, with no way to ask for more."""
    return {"items": RECORDS[:20], "total": 20}


@server.tool()
def list_camel_total(limit: int = 20) -> CamelPage:
    """List records with a differently named total."""
    return {"items": RECORDS[:limit], "totalCount": len(RECORDS)}


@server.tool()
def list_strict_limit(limit: int = 20) -> CountedPage:
    """List records but reject large limits with an error."""
    if limit > 50:
        raise ToolError("Limit too large.")
    return {"items": RECORDS[:limit], "total": len(RECORDS)}


@server.tool()
def list_zero_pages(page: int = 0) -> Page:
    """List records on pages that start at zero. Only two pages exist."""
    return {"items": RECORDS[page * 45 : (page + 1) * 45]}


@server.tool()
def list_text_notice(limit: int = 20) -> Annotated[CallToolResult, Page]:
    """List records and put the warning in a separate text block."""
    items = RECORDS[:limit]
    content = []
    if len(items) < len(RECORDS):
        text = f"[TRUNCATED] Showing {len(items)} of {len(RECORDS)}."
        content.append(TextContent(type="text", text=text))
    return CallToolResult(content=content, structured_content={"items": items})


if __name__ == "__main__":
    server.run(transport="stdio")
