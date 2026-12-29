"""Run a bounded check on one explicitly approved MCP tool."""

import asyncio
import math
from dataclasses import dataclass, field

from mcp import ClientSession, RequestTimeoutError

from .response import Page, Unclear, read_page


@dataclass(frozen=True)
class Result:
    status: str
    evidence: tuple[str, ...]
    calls: int
    fix: str | None = None
    item_counts: dict[str, int] = field(default_factory=dict)


def decide(
    normal: Page,
    larger: Page | None,
    following: Page | None,
    expected: int | None,
    evidence: list[str],
    cross: Page | None = None,
) -> str:
    """Only run after confirming the normal request is stable."""
    count = len(normal.ids)
    if expected is not None:
        evidence.append(f"Expected count is {expected}.")
    if normal.total is not None:
        evidence.append(f"The tool reported a total of {normal.total}.")
        if normal.total < count:
            raise Unclear("The reported total is smaller than the returned list.")

    for other in (larger, following, cross):
        if other is not None and other.items_key != normal.items_key:
            raise Unclear("The list field changed between requests.")
    if larger is not None and not normal.ids <= larger.ids:
        raise Unclear("The larger request lost original IDs.")

    probes = [page for page in (larger, following) if page is not None]
    seen = normal.ids.union(*(page.ids for page in probes))
    if cross is not None:
        # Kept out of probes. A filtered total differs, and no new IDs proves nothing.
        seen |= cross.ids
    if expected is not None and len(seen) > expected:
        raise Unclear("Observed more distinct IDs than the expected count.")
    # New IDs from a stable list outrank a total that is too small to be true.
    wrong_total = normal.total is not None and normal.total < len(seen)
    if expected is not None and normal.total == count < expected and not wrong_total:
        # The total is only the page length, so the known count decides.
        wrong_total = normal.notice not in ("clear", "weak")
    if expected is not None and normal.total not in (None, expected) and not wrong_total:
        raise Unclear("The expected count and reported total disagree.")

    # Five proofs: a larger list, a new page, a cross-check, the total or a known count.
    known = expected if expected is not None else normal.total
    new_ids = len(seen) > count
    if not new_ids:
        # Without new IDs, a total that moves means the data may be changing.
        if len({page.total for page in (normal, *probes)} - {None}) > 1:
            raise Unclear("Counts changed across requests.")
        if known is None:
            raise Unclear("No independent count or additional IDs. A cap is possible.")
        if known == count:
            if normal.notice in ("clear", "weak"):
                raise Unclear("A possible continuation conflicts with the matching count.")
            # Some servers report the page length as the total.
            if count and expected is None and not probes:
                raise Unclear("Only the tool's own total supports this list. "
                              "Set a limit, paging field or expected count.")
            evidence.append("The number of distinct IDs matches the count.")
            return "PASS"

    if wrong_total:
        evidence.append("The reported total was too small. More records exist.")
    if normal.notice == "denied":
        evidence.append("The first reply wrongly claimed to be complete.")
        return "FAIL"
    if normal.notice == "clear":
        evidence.append("The first reply clearly said the list was incomplete.")
        return "WARN" if wrong_total else "PASS"
    if normal.notice == "weak":
        evidence.append("The only warning was indirect or buried in metadata.")
        return "WARN"
    if normal.total is not None and not wrong_total:
        evidence.append("The total showed a gap, but the reply had no clear warning.")
        return "WARN"
    evidence.append("The first reply gave no warning that items were missing.")
    return "FAIL"


async def check_tool(
    session: ClientSession,
    name: str,
    *,
    approved: bool = False,
    arguments: dict | None = None,
    items_key: str | None = None,
    id_key: str = "id",
    expected_count: int | None = None,
    limit_arg: str | None = None,
    larger_limit: int = 100,
    offset_arg: str | None = None,
    cursor_arg: str | None = None,
    page_arg: str | None = None,
    first_page: int = 1,
    cross_check: dict | None = None,
    timeout: float = 5,
    max_calls: int = 5,
) -> Result:
    """Use the supplied paging controls only. Preserve filters on every call."""
    if approved is not True:
        return Result("SKIP", ("Tool has no explicit approval.",), 0)
    if type(max_calls) is not int or max_calls < 2:
        raise ValueError("Allow at least two calls for the stability check.")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("A positive, finite timeout is required.")
    if expected_count is not None and (type(expected_count) is not int or expected_count < 0):
        raise ValueError("Expected count must be a nonnegative integer.")
    paging = [k for k in (offset_arg, cursor_arg, page_arg) if k is not None]
    if len(paging) > 1 or limit_arg in paging:
        raise ValueError("Use one paging method, separate from the limit.")

    args = dict(arguments or {})
    if type(larger_limit) is not int or larger_limit < 1:
        raise ValueError("Use a positive integer for the higher limit.")
    for key in (limit_arg, offset_arg, page_arg):
        if key in args and (type(args[key]) is not int or args[key] < 0):
            raise ValueError("Limit, offset and page must be nonnegative integers.")
    if cursor_arg in args or any(args.get(key, 0) > 1 for key in (offset_arg, page_arg)):
        raise ValueError("Start from the first page.")

    if cross_check is not None and (not cross_check or cross_check.keys() & {
            *args, limit_arg, offset_arg, cursor_arg, page_arg}):
        raise ValueError("A cross-check must add a filter and leave other inputs alone.")

    calls = 0
    evidence = []
    counts = {}

    async def request(label: str, params: dict) -> Page | None:
        nonlocal calls
        calls += 1
        # One session request per attempt. Do not retry or answer input requests.
        try:
            async with asyncio.timeout(timeout):
                reply = await session.call_tool(name, params, read_timeout_seconds=timeout)
        except (TimeoutError, RequestTimeoutError):
            raise Unclear(f"{label} timed out.") from None
        except Exception:
            # SDK errors can include secrets and private response bodies.
            raise Unclear(f"{label} failed at the MCP client.") from None
        page = read_page(reply, items_key, id_key)
        if page is None and label != "Normal":
            raise Unclear(f"{label} did not return a list.")
        if page is not None:
            counts[label.lower().replace(" ", "_")] = len(page.ids)
            if label == "Normal" and page.total is not None:
                counts["reported_total"] = page.total
            if label == "Normal":
                evidence.append(f"The first call returned {len(page.ids)} distinct IDs.")
        return page

    async def probe(label: str, params: dict) -> Page | None:
        """A failed extra check adds no proof, but must not erase other proof."""
        try:
            page = await request(label, params)
        except Unclear as reason:
            evidence.append(f"{label} check gave no evidence. {reason}")
            return None
        added = len(page.ids - normal.ids)
        evidence.append(f"{label} check returned {len(page.ids)} IDs, including {added} new IDs.")
        return page

    try:
        normal = await request("Normal", args)
        if normal is None:
            return Result("SKIP", ("Normal reply was not a list.",), calls)

        larger = following = None
        # Always leave room for a final normal request.
        if limit_arg:
            if larger_limit <= max(len(normal.ids), args.get(limit_arg, 0)):
                evidence.append(f"No higher limit check. Raise larger_limit above {larger_limit} "
                                "if the tool allows it.")
            elif calls + 1 < max_calls:
                larger = await probe("Higher limit", {**args, limit_arg: larger_limit})
            else:
                evidence.append("Call budget prevented the higher limit check.")

        next_args = None
        if offset_arg and normal.ids:
            next_args = {**args, offset_arg: args.get(offset_arg, 0) + len(normal.ids)}
        elif cursor_arg and normal.cursor is not None:
            next_args = {**args, cursor_arg: normal.cursor}
        elif page_arg:
            next_args = {**args, page_arg: args.get(page_arg, first_page) + 1}
        if next_args is not None:
            if calls + 1 < max_calls:
                following = await probe("Next page", next_args)
            else:
                evidence.append("Call budget prevented the next page check.")

        cross = None
        if cross_check:
            if calls + 1 < max_calls:
                cross = await probe("Cross", {**args, **cross_check})
            else:
                evidence.append("Call budget prevented the cross check.")

        last = await request("Repeat", args)
        if last.ids != normal.ids:
            raise Unclear("The repeated normal request returned different IDs.")
        if last != normal:
            raise Unclear("The list field, total or disclosure changed during the check.")
        evidence.append(f"Repeating the first call returned the same {len(normal.ids)} IDs.")
        if expected_count is not None:
            counts["expected"] = expected_count
        status = decide(normal, larger, following, expected_count, evidence, cross)
    except Unclear as reason:
        return Result("CAN'T TELL", (*evidence, str(reason)), calls, item_counts=counts)

    fix = None
    if status in ("WARN", "FAIL"):
        fix = "Add a top-level truncated flag and show the returned and total counts in a warning."
    return Result(status, tuple(evidence), calls, fix, counts)
