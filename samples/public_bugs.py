"""Small local copies of list bugs that real MCP projects reported in public.

Run with python -m samples.public_bugs before, or after for the fixed versions.
We wrote this code and invented the records. Tool names, reply shapes, page sizes
and record counts follow the public reports linked in public_bugs.toml.
"""

import json
import sys
from typing import Annotated

from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent
from pydantic import Field

before = MCPServer("Public bugs, as reported")
after = MCPServer("Public bugs, after the fix")

KINDS = ("question", "action")
STATUSES = ("active", "inactive")
TAGS = ("setup", "billing", "login")


def rows(count, key="id"):
    return [{key: f"rec-{n}", "name": f"Example {n}"} for n in range(1, count + 1)]


def text(value):
    """Reply like servers that send JSON text without structured data."""
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(value))])


def only(items, value, choices):
    """Filter invented records whose hidden field cycles through the choices."""
    if value is None:
        return items
    return [row for n, row in enumerate(items) if choices[n % len(choices)] == value]


# Yuzu: a fixed cap of 100. Its filters run before the cap. The fix added a limit, but still no warning.
@before.tool(name="list_definitions")
def yuzu_before(type: str | None = None) -> CallToolResult:
    return text(only(rows(246), type, KINDS)[:100])


@after.tool(name="list_definitions")
def yuzu_after(type: str | None = None,
               limit: Annotated[int, Field(ge=1, le=1000)] = 100) -> CallToolResult:
    return text({"definitions": only(rows(272), type, KINDS)[:limit]})


# Mendeley: the first 20 folders, sent as a JSON string. The fix returns them all.
@before.tool(name="mendeley_list_folders")
def mendeley_before() -> str:
    return json.dumps(rows(28)[:20])


@after.tool(name="mendeley_list_folders")
def mendeley_after() -> str:
    return json.dumps(rows(28))


# CharmHealth: page one of the medications, with the page length as the total.
# Its status filter runs after the cut, so it only sees the first 50.
def medications(items, page_size):
    return {"medications": items, "total_count": page_size, "filtered_count": page_size}


@before.tool(name="managePatientDrugs")
def charm_before(status_filter: str | None = None, limit: int | None = None) -> dict:
    page = rows(51, "patient_medication_id")[:50]
    shown = only(page, status_filter, STATUSES)
    return medications(shown[:limit], len(page)) | {
        "guidance": f"Patient has {len(page)} total medications."}


@after.tool(name="managePatientDrugs")
def charm_after(page: int = 1, per_page: Annotated[int, Field(ge=1, le=100)] = 50) -> dict:
    everything = rows(51, "patient_medication_id")
    start = (page - 1) * per_page
    items = everything[start : start + per_page]
    cut = start + per_page < len(everything)
    guidance = f"Showing {len(items)} of {len(items)} medications on this page."
    if cut:
        guidance += " WARNING: this is NOT the patient's complete medication list."
    return medications(items, len(items)) | {"list_truncated": cut, "guidance": guidance}


# Apache Answer: always five questions. The tag filter runs before the cut. The fix added pages, but still no warning.
@before.tool(name="get_questions")
def answer_before(keyword: str = "", tag: str | None = None) -> CallToolResult:
    return text(only(rows(12, "question_id"), tag, TAGS)[:5])


@after.tool(name="get_questions")
def answer_after(keyword: str = "", tag: str | None = None,
                 page: int = 1, page_size: int = 5) -> CallToolResult:
    size = min(page_size, 50)
    return text(only(rows(12, "question_id"), tag, TAGS)[(page - 1) * size : page * size])


# GENesis-AGI: the total is there, but nothing says the list was cut.
@before.tool(name="follow_up_list")
def genesis_before(limit: int = 20) -> dict:
    return {"follow_ups": rows(241)[:limit], "total": 241}


@after.tool(name="follow_up_list")
def genesis_after(limit: int = 20) -> dict:
    reply = genesis_before(limit)
    shown = len(reply["follow_ups"])
    if shown < 241:
        reply["message"] = (f"TRUNCATED LISTING: showing {shown} of 241. Absence from this "
                            "list is NOT absence from the store.")
    return reply


# Source Library: total and returned disagree, with no warning and no next page.
@before.tool(name="search_within_book")
def library_before(query: str) -> CallToolResult:
    return text({"total": 382, "returned": 50, "results": rows(382, "page")[:50]})


@after.tool(name="search_within_book")
def library_after(query: str, offset: int = 0) -> CallToolResult:
    items = rows(382, "page")[offset : offset + 50]
    end = offset + len(items)
    reply = {"total": 382, "returned": len(items), "offset": offset,
             "next_offset": end if end < 382 else None, "truncated": end < 382}
    if end < 382:
        reply["truncation_note"] = (f"Showing results {offset + 1}–{end} of 382. "
                                    "This is NOT the full set.")
    return text(reply | {"results": items})


# Lumenqraph: at most 200 contracts and no way to reach the rest.
@before.tool(name="list_contracts")
def lumen_before() -> CallToolResult:
    return text({"contracts": rows(250, "contract_id")[:200]})


@after.tool(name="list_contracts")
def lumen_after(cursor: str | None = None) -> CallToolResult:
    start = int(cursor or 0)
    items = rows(250, "contract_id")[start : start + 200]
    more = start + 200 < 250
    return text({"contracts": items, "has_more": more,
                 "next_cursor": str(start + 200) if more else None})


# MediKeep: 50 of 120 lab results, with a count that is only the page length.
@before.tool(name="list_lab_results")
def medikeep_before(limit: int = 50, skip: int = 0) -> CallToolResult:
    items = rows(120)[skip : skip + limit]
    return text({"items": items, "count": len(items)})


@after.tool(name="list_lab_results")
def medikeep_after(limit: int = 50, skip: int = 0) -> CallToolResult:
    items = rows(120)[skip : skip + limit]
    reply = {"items": items, "count": len(items), "has_more": len(items) >= limit}
    if reply["has_more"]:
        reply["hint"] = f"Results were truncated at limit={limit}; more records may exist."
    return text(reply)


# ClickUp CLI: the limit drops rows, but has_more only describes the remote server.
def clickup(limit, page):
    everything = rows(3) if page == 0 else []
    items = everything[:limit]
    pagination = {"style": "page", "page": page, "last_page": True, "has_more": False,
                  "returned": len(items), "all": False}
    return {"items": items, "pagination": pagination}, len(items) < len(everything)


@before.tool(name="clickup_task_list")
def clickup_before(limit: int = 100, page: int = 0) -> CallToolResult:
    return text(clickup(limit, page)[0])


@after.tool(name="clickup_task_list")
def clickup_after(limit: int = 100, page: int = 0) -> CallToolResult:
    reply, cut = clickup(limit, page)
    reply["pagination"]["truncated"] = cut
    return text(reply)


# Frodo: 28 of 195 journeys fit the size budget. The warning was deep in metadata.
def journeys(page_size, page_offset):
    items = rows(195, "_id")[page_offset : page_offset + min(page_size, 28)]
    end = page_offset + len(items)
    metadata = {"pagination": {"isPartial": end < 195, "nextPageOffset": end}}
    return {"data": items, "metadata": metadata}, end


@before.tool(name="readJourneys")
def frodo_before(pageSize: int = 200, pageOffset: int = 0) -> CallToolResult:
    return text(journeys(pageSize, pageOffset)[0])


@after.tool(name="readJourneys")
def frodo_after(pageSize: int = 200, pageOffset: int = 0) -> CallToolResult:
    reply, end = journeys(pageSize, pageOffset)
    top = {"truncated": end < 195, "returned": len(reply["data"]), "total": 195}
    if end < 195:
        top |= {"nextPageOffset": end, "warning": "This result is not complete."}
    return text(top | reply)


if __name__ == "__main__":
    {"before": before, "after": after}[sys.argv[1]].run(transport="stdio")
