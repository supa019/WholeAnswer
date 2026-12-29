"""Expose the same sample tool with either the original or the fixed reply."""

import sys

from mcp.server import MCPServer

from samples.broken import list_silent
from samples.honest import list_clear

if __name__ == "__main__":
    server = MCPServer("WholeAnswer demo")
    handler = list_clear if sys.argv[1:] == ["fixed"] else list_silent
    server.tool(name="list_records")(handler)
    server.run(transport="stdio")
