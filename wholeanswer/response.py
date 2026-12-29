"""Keep only the information needed to compare two tool replies."""

import json
import re
from dataclasses import dataclass, field

from mcp.types import CallToolResult, TextContent

# Common names for the same four ideas. Servers are free to choose any of them.
FLAGS = ("truncated", "is_truncated", "isTruncated", "incomplete", "partial", "is_partial",
         "isPartial", "has_more", "hasMore", "has_next", "hasNext", "has_next_page", "hasNextPage")
TOTALS = ("total", "total_count", "totalCount", "total_results", "totalResults")
CURSORS = ("nextCursor", "next_cursor", "nextPageToken", "next_page_token")
NEXT_LINKS = ("next", "next_page", "nextPage", "next_offset", "nextOffset", "nextPageOffset")

# Check denials first so "not truncated" never counts as a warning.
DENIED = re.compile(
    r"\b(?:not|isn't|aren't|never) (?:truncated|incomplete|partial)\b"
    r"|\b(?:no|0) more (?:results|records|items|pages)\b"
    r"|\b(?:truncated|incomplete|partial)\s*[:=]\s*(?:false|no)\b"
)
SHOWING = re.compile(
    r"\b(?:showing|returned|displaying) (?:([\d,]*\d)\s*(?:-|–|to)\s*)?([\d,]*\d)"
    r"(?: \w+)? (?:out )?of ([\d,]*\d)\b"
)
CLEAR = re.compile(
    r"^\W*truncated\b"
    r"|\b(?:incomplete|truncated|partial) (?:list|listing|results?|response)\b"
    r"|\b(?:list|listing|results?|response) (?:is|are|was|were) (?:incomplete|truncated|partial)\b"
    r"|\bmore (?:results|records|items) (?:are )?available\b"
)
WEAK = re.compile(r"\b(?:showing|partial|truncated|incomplete)\b")


def flag_values(data: dict) -> list:
    """Known flags, plus names such as list_truncated."""
    return [value for key, value in data.items()
            if key in FLAGS or key.lower().endswith("truncated")]


class Unclear(Exception):
    """A safe reason for stopping a check. Never include server text."""


@dataclass(frozen=True)
class Page:
    ids: frozenset[int | str] = field(repr=False)
    items_key: str | None = field(repr=False)
    total: int | None
    notice: str
    # Opaque tokens can rotate between otherwise identical requests.
    cursor: str | None = field(repr=False, compare=False)


def decode(text: str):
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def payload(reply: CallToolResult):
    if reply.is_error:
        raise Unclear("The tool reported an error.")
    if reply.structured_content is not None:
        value = reply.structured_content
        # The Python SDK can wrap a whole reply as {"result": reply}, or as
        # {"result": "<JSON text>"} when the tool returns json.dumps(...).
        if isinstance(value, dict) and value.keys() == {"result"}:
            inner = value["result"]
            if isinstance(inner, dict):
                return inner
            inner = decode(inner) if isinstance(inner, str) else None
            if isinstance(inner, (dict, list)):
                return inner
        return value
    values = [decode(block.text) for block in reply.content if isinstance(block, TextContent)]
    containers = [value for value in values if isinstance(value, (dict, list))]
    # One JSON block may sit beside plain notices. Several could be split rows.
    if len(containers) == 1:
        return containers[0]
    if len(values) == 1 and values[0] is not None:
        return values[0]
    raise Unclear("No usable structured data or JSON text.")


def next_token(data: dict) -> str | None:
    """Read an opaque next-page token without interpreting it."""
    for key in CURSORS:
        token = data.get(key)
        if token is not None and not isinstance(token, str):
            raise Unclear("Invalid next-page cursor.")
        # MCP says an empty cursor is valid. Google-style page tokens use "" for the end.
        if token or (token == "" and key in ("nextCursor", "next_cursor")):
            return token
    return None


def message_claim(message: str) -> str:
    """Classify one sentence as clear, denied, weak or none."""
    text = message.strip().lower()
    if DENIED.search(text):
        return "denied"
    if shown := SHOWING.search(text):
        first, last, total = (int(n.replace(",", "")) if n else None for n in shown.groups())
        returned = last if first is None else last - first + 1
        return "clear" if returned < total else "denied"
    if CLEAR.search(text):
        return "clear"
    return "weak" if WEAK.search(text) else "none"


def notice(data: dict, nested: list[dict], text: list[str]) -> str:
    """Check only response metadata. Text inside an item is never a warning."""
    flags = flag_values(data)
    messages = [data.get("warning"), data.get("message"), *text]
    claims = [message_claim(s) for s in messages if isinstance(s, str)]
    clear = any(flag is True for flag in flags) or "clear" in claims
    denied = any(flag is False for flag in flags) or "denied" in claims
    if clear and denied:
        raise Unclear("The response gives conflicting completion signals.")
    if clear:
        return "clear"
    if denied:
        return "denied"
    if "weak" in claims or data.get("warning"):
        return "weak"
    for part in (data, *nested):
        if next_token(part) is not None or any(part.get(key) for key in NEXT_LINKS):
            return "weak"
    if any(part.get("warning") or any(flag_values(part)) for part in nested):
        return "weak"
    return "none"


def read_page(reply: CallToolResult, items_key: str | None, id_key: str) -> Page | None:
    value = payload(reply)
    if isinstance(value, list):
        if items_key is not None:
            raise Unclear("The configured item field was missing.")
        data, rows = {}, value
    elif isinstance(value, dict):
        data = value
        if items_key is None:
            arrays = [key for key, v in data.items() if isinstance(v, list)]
            if len(arrays) > 1:
                raise Unclear("More than one list. Specify the item field.")
            if not arrays:
                if any(k in data for k in ("items", "results", "data", "records")):
                    raise Unclear("The expected list is missing or malformed.")
                return None
            items_key = arrays[0]
        rows = data.get(items_key)
        if not isinstance(rows, list):
            raise Unclear("The configured item field is not a list.")
    else:
        return None

    ids = set()
    for row in rows:
        key = row.get(id_key) if isinstance(row, dict) else None
        if type(key) not in (int, str) or key == "":
            raise Unclear("Missing or invalid item ID.")
        if key in ids:
            raise Unclear("Duplicate item IDs in one reply.")
        ids.add(key)

    # Only inspect known metadata locations, never arbitrary item fields.
    nested = []
    for parent in (data, data.get("metadata"), data.get("meta")):
        if isinstance(parent, dict):
            if parent is not data:
                nested.append(parent)
            if isinstance(parent.get("pagination"), dict):
                nested.append(parent["pagination"])

    # A null total means "unknown", so treat it like a missing one.
    totals = [part[key] for part in [data, *nested] for key in TOTALS
              if part.get(key) is not None]
    if any(type(n) is not int or n < 0 for n in totals):
        raise Unclear("Invalid total for the returned list.")
    if len(set(totals)) > 1:
        raise Unclear("Reported totals disagree.")
    total = totals[0] if totals else None
    cursor = next((token for part in [data, *nested]
                   if (token := next_token(part)) is not None), None)
    # Some MCP servers put a human-readable notice beside structured data.
    # Ignore JSON copies of the items so item text cannot count as a warning.
    text = [
        block.text for block in reply.content
        if isinstance(block, TextContent) and decode(block.text) is None
    ]
    return Page(frozenset(ids), items_key, total, notice(data, nested, text), cursor)
