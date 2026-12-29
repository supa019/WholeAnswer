"""Connect locally and list tools without calling them."""

import asyncio
import os
import re
import shutil
import sys
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import httpx2
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

STARTUP_TIMEOUT = 15
MAX_PAGES = 100


class SetupError(Exception):
    """Only use fixed, safe messages here, never server or config contents."""


def executable(name: str) -> str:
    """Resolve at launch so configs can move between computers."""
    # Use this environment's Python even when the user has not activated it.
    found = sys.executable if name == "python" else shutil.which(name)
    if not found:
        raise SetupError("Server executable not found.")
    return str(Path(found).absolute())


def selected_env(names: list[str]) -> dict[str, str]:
    """Pass on chosen variables. Their values never enter a config or report."""
    missing = [name for name in names if name not in os.environ]
    if missing:
        raise SetupError("Set these environment variables first: " + ", ".join(missing))
    return {name: os.environ[name] for name in names}


@asynccontextmanager
async def connect(target: list[str] | str, env: list[str] | None = None):
    async with AsyncExitStack() as stack:
        if isinstance(target, str):
            # Ignore proxy settings even on a machine with a global HTTP proxy.
            http = await stack.enter_async_context(httpx2.AsyncClient(trust_env=False))
            transport = streamable_http_client(target, http_client=http)
        else:
            params = StdioServerParameters(
                command=executable(target[0]), args=target[1:], env=selected_env(env or []),
            )
            quiet = stack.enter_context(open(os.devnull, "w"))
            transport = stdio_client(params, errlog=quiet)
        try:
            async with asyncio.timeout(STARTUP_TIMEOUT):
                client = await stack.enter_async_context(
                    Client(transport, read_timeout_seconds=STARTUP_TIMEOUT)
                )
        except TimeoutError:
            raise
        except Exception:
            # The original error can include private server output.
            raise SetupError(
                "Could not connect to the server. Run its command or open its URL to see why. "
                "For a server in another environment, use the full path to that Python."
            ) from None
        yield client


async def catalogue(client: Client) -> dict:
    """Stop on incomplete discovery instead of giving a partial tool list."""
    tools = {}
    seen = set()
    cursor = None
    async with asyncio.timeout(STARTUP_TIMEOUT):
        for _ in range(MAX_PAGES):
            page = await client.list_tools(cursor=cursor)
            for tool in page.tools:
                if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", tool.name):
                    raise SetupError("Unsupported tool name. No tools were called.")
                if tool.name in tools:
                    raise SetupError("Duplicate tool name. No tools were called.")
                tools[tool.name] = tool
            cursor = page.next_cursor
            if cursor is None:
                return tools
            if cursor in seen:
                raise SetupError("Tool list repeated a cursor. Discovery stopped.")
            seen.add(cursor)  # Even the empty string is a valid cursor.
    raise SetupError("Too many tool list pages. Discovery stopped.")


def suggestions(tool) -> tuple[bool, dict]:
    """Suggest settings from the schema. Hints never grant permission."""
    schema = tool.output_schema or {}
    fields = schema.get("properties", {})
    arrays = [key for key, spec in fields.items()
              if isinstance(spec, dict) and spec.get("type") == "array"]
    options = {}
    if len(arrays) == 1 and arrays[0] in ("items", "results", "records", "data", "result"):
        options["items_key"] = arrays[0]

    inputs = tool.input_schema.get("properties", {})
    for key in ("limit", "pageSize", "page_size", "max_results"):
        if key in inputs:
            options["limit_arg"] = key
            break
    for key, setting in (("offset", "offset_arg"), ("pageOffset", "offset_arg"),
                         ("cursor", "cursor_arg"), ("page", "page_arg")):
        if key in inputs:
            options[setting] = key
            break

    likely = (bool(arrays) or schema.get("type") == "array" or bool(options)
              or tool.name.lower().startswith(("list", "search", "find")))
    return likely, options
