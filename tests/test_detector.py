"""Small, controlled replies for the detection rules."""

import asyncio

import pytest
from mcp.types import CallToolResult, TextContent

from wholeanswer.detector import check_tool

pytestmark = pytest.mark.anyio


def page(*ids, **fields):
    return {"items": [{"id": key} for key in ids], **fields}


class Session:
    """Record requests and return one prepared response per call."""

    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    async def call_tool(self, name, arguments, read_timeout_seconds):
        self.calls.append(arguments)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, CallToolResult):
            return reply
        return CallToolResult(content=[], structuredContent=reply)


async def check(*replies, **options):
    return await check_tool(Session(*replies), "search", approved=True, **options)


@pytest.mark.parametrize("approval", [False, None, "yes", 1])
async def test_only_explicit_approval_allows_a_call(approval):
    session = Session()
    result = await check_tool(session, "search", approved=approval)
    assert result.status == "SKIP"
    assert result.evidence and result.calls == 0 and not session.calls


async def test_preserve_filters_and_repeat_the_normal_call():
    normal = page(1, 2)
    session = Session(normal, page(1, 2, 3), page(2, 3), page(2, 1))
    args = {"category": "books"}
    result = await check_tool(
        session, "search", approved=True, arguments=args,
        limit_arg="size", offset_arg="start",
    )
    assert session.calls == [args, {**args, "size": 100}, {**args, "start": 2}, args]
    assert result.calls == 4
    assert result.status == "FAIL" and result.fix
    assert "1 new" in " ".join(result.evidence)


async def test_cursor_is_used_once_and_kept_private():
    normal = page("private-id", nextCursor="private-cursor")
    session = Session(normal, page("new-id"), normal)
    result = await check_tool(session, "search", approved=True, cursor_arg="cursor")
    assert session.calls == [{}, {"cursor": "private-cursor"}, {}]
    assert result.status == "WARN" and result.fix
    assert "private" not in repr(result)


async def test_count_alone_cannot_prove_more_distinct_items():
    normal = page(1)
    result = await check(normal, page(1, 1), normal, limit_arg="limit")
    assert result.status == "CAN'T TELL"


@pytest.mark.parametrize("normal", [
    page(1, 1), page(True), page(None), page(""), {"items": [{"name": "x"}]},
    {"items": [], "results": []}, {"items": "unavailable"}, page(1, total=True),
    page(1, total=0), page(1, total=-1), page(1, total=1, truncated=True),
])
async def test_unreliable_data_is_inconclusive(normal):
    result = await check(normal, normal, expected_count=2)
    assert result.status == "CAN'T TELL" and result.evidence


@pytest.mark.parametrize("fields,status", [
    ({"truncated": True}, "PASS"),
    ({"warning": "Incomplete list. Showing 1 of 2."}, "PASS"),
    ({"metadata": {"pagination": {"truncated": True}}}, "WARN"),
    ({"warning": "Not truncated"}, "FAIL"),
    ({"truncated": False}, "FAIL"),
    ({}, "FAIL"),
])
async def test_only_a_clear_notice_earns_a_partial_pass(fields, status):
    normal = page(1, **fields)
    result = await check(normal, normal, expected_count=2)
    assert result.status == status
    assert bool(result.fix) == (status in {"WARN", "FAIL"})


async def test_disclosure_alone_does_not_prove_a_gap():
    normal = page(1, truncated=True)
    assert (await check(normal, normal)).status == "CAN'T TELL"


async def test_custom_fields_and_matching_expected_count():
    normal = {"books": [{"isbn": "a"}]}
    result = await check(normal, normal, items_key="books", id_key="isbn", expected_count=1)
    assert result.status == "PASS"


async def test_larger_response_must_include_the_original_ids():
    normal = page(1)
    result = await check(normal, page(2, 3), normal, limit_arg="limit")
    assert result.status == "CAN'T TELL"


async def test_repeat_catches_changed_total():
    result = await check(page(1, total=1), page(1, total=2))
    assert result.status == "CAN'T TELL"


async def test_budget_reserves_the_last_normal_call():
    normal = page(1)
    session = Session(normal, normal, normal)
    result = await check_tool(
        session, "search", approved=True, limit_arg="limit", offset_arg="offset",
        max_calls=3,
    )
    assert session.calls == [{}, {"limit": 100}, {}]
    assert result.status == "CAN'T TELL" and result.calls == 3


async def test_an_error_does_not_leak_private_data():
    result = await check(page("private-id"), RuntimeError("private message"))
    assert result.status == "CAN'T TELL"
    assert result.calls == 2 and "private" not in repr(result)


async def test_timeout_even_if_the_client_ignores_the_deadline():
    class Slow:
        async def call_tool(self, *args, **kwargs):
            await asyncio.sleep(2)
            raise AssertionError("Missed the timeout")

    result = await check_tool(Slow(), "search", approved=True, timeout=0.02)
    assert result.status == "CAN'T TELL" and result.calls == 1
    assert "timed out" in " ".join(result.evidence)


async def test_json_text_works_without_structured_data():
    text = TextContent(type="text", text='[{"id": 1}]')
    normal = CallToolResult(content=[text])
    assert (await check(normal, normal, expected_count=1)).status == "PASS"


async def test_one_based_page_requests_can_prove_a_gap():
    normal = page(1)
    session = Session(normal, page(2), normal)
    result = await check_tool(session, "search", approved=True, page_arg="page")
    assert session.calls == [{}, {"page": 2}, {}]
    assert result.status == "FAIL"


async def test_empty_cursor_is_still_a_cursor():
    normal = page(1, next_cursor="")
    session = Session(normal, page(2), normal)
    result = await check_tool(session, "search", approved=True, cursor_arg="after")
    assert session.calls == [{}, {"after": ""}, {}]
    assert result.status == "WARN"


async def test_total_change_on_the_middle_call_is_unreliable():
    normal = page(1, total=1)
    result = await check(normal, page(1, total=3), normal, limit_arg="limit")
    assert result.status == "CAN'T TELL"


async def test_separate_visible_warning_can_disclose_a_gap():
    text = TextContent(type="text", text="TRUNCATED LISTING: showing one of two.")
    normal = CallToolResult(content=[text], structuredContent=page(1, total=2))
    result = await check(normal, normal)
    assert result.status == "PASS"


async def test_item_text_does_not_count_as_a_warning():
    normal = {"items": [{"id": 1, "warning": "Incomplete list. Private note."}]}
    result = await check(normal, normal, expected_count=2)
    assert result.status == "FAIL"
    assert "Private note" not in repr(result)


async def test_server_error_body_is_discarded(capsys):
    text = TextContent(type="text", text="private error text")
    result = await check(CallToolResult(content=[text], isError=True))
    assert result.status == "CAN'T TELL"
    assert "private" not in repr(result)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("options", [
    {"timeout": float("inf")}, {"max_calls": 1}, {"expected_count": -1},
    {"limit_arg": "size", "offset_arg": "size"}, {"larger_limit": 0},
    {"page_arg": "page", "arguments": {"page": "bad"}},
])
async def test_invalid_bounds_are_rejected_before_calls(options):
    session = Session()
    with pytest.raises(ValueError):
        await check_tool(session, "search", approved=True, **options)
    assert session.calls == []


async def test_never_compare_two_different_list_fields():
    normal = page(1)
    other = {"books": [{"id": 1}, {"id": 2}]}
    result = await check(normal, other, normal, limit_arg="limit")
    assert result.status == "CAN'T TELL"


async def test_default_approval_is_off():
    session = Session()
    result = await check_tool(session, "search")
    assert result.status == "SKIP" and session.calls == []


def with_text(reply, **extra):
    return CallToolResult(content=[TextContent(type="text", text=reply)], structuredContent=extra)


@pytest.mark.parametrize("fields,status", [
    # Different names for a clear flag, a total and a next page.
    ({"isTruncated": True}, "PASS"), ({"has_more": True}, "PASS"), ({"hasNextPage": True}, "PASS"),
    ({"total_count": 2}, "WARN"), ({"totalCount": 2}, "WARN"),
    ({"nextPageToken": "t"}, "WARN"), ({"next": "/page/2"}, "WARN"),
    ({"pagination": {"nextCursor": "t"}}, "WARN"), ({"meta": {"has_more": True}}, "WARN"),
    # An empty Google-style token, a null total and a null cursor say nothing.
    ({"nextPageToken": ""}, "FAIL"), ({"total": None}, "FAIL"), ({"nextCursor": None}, "FAIL"),
    # Saying "complete" about a partial list is worse than saying nothing.
    ({"total": 2, "truncated": False}, "FAIL"), ({"has_more": False}, "FAIL"),
])
async def test_common_disclosure_fields(fields, status):
    normal = page(1, **fields)
    result = await check(normal, page(1, 2), normal, limit_arg="limit")
    assert result.status == status, result.evidence


@pytest.mark.parametrize("message,status", [
    ("Results truncated: showing 1 of 2", "PASS"), ("This list is incomplete.", "PASS"),
    ("Showing 1 of 2.", "PASS"), ("Showing 1-1 of 1,000 records", "PASS"),
    ("Returned 1 results out of 2", "PASS"), ("More results available.", "PASS"),
    ("Partial data", "WARN"), ("Something odd happened", "WARN"),
    ("The list is not truncated.", "FAIL"), ("No more results available.", "FAIL"),
    ("Truncated: false", "FAIL"), ("Showing 1 of 1", "FAIL"),
])
async def test_warning_wording(message, status):
    normal = page(1, warning=message)
    result = await check(normal, normal, expected_count=2)
    assert result.status == status, result.evidence


async def test_unrelated_message_is_not_a_warning():
    normal = page(1, message="Fetched from cache")
    assert (await check(normal, normal, expected_count=2)).status == "FAIL"


@pytest.mark.parametrize("fields", [
    {"truncated": True, "has_more": False}, {"truncated": True, "message": "Not truncated"},
    {"total": 2, "metadata": {"total": 3}}, {"nextCursor": 5}, {"total": "2"},
])
async def test_contradictory_metadata_is_inconclusive(fields):
    normal = page(1, **fields)
    assert (await check(normal, normal, expected_count=2)).status == "CAN'T TELL"


async def test_bracketed_text_notice_counts_as_a_warning():
    normal = with_text("[TRUNCATED] Showing 1 of 2.", **page(1))
    assert (await check(normal, normal, expected_count=2)).status == "PASS"


async def test_json_copy_of_items_is_not_a_notice():
    normal = with_text('{"items": [{"id": 1, "note": "Incomplete list"}]}', **page(1))
    assert (await check(normal, normal, expected_count=2)).status == "FAIL"


async def test_one_json_block_can_sit_beside_a_notice():
    blocks = [TextContent(type="text", text=t) for t in ('{"items": [{"id": 1}]}', "Incomplete list")]
    normal = CallToolResult(content=blocks)
    assert (await check(normal, normal, expected_count=2)).status == "PASS"
    split = CallToolResult(content=[TextContent(type="text", text='{"id": 1}')] * 2)
    assert (await check(split, split, expected_count=2)).status == "CAN'T TELL"


@pytest.mark.parametrize("extra,status", [({}, "FAIL"), ({"nextCursor": "t"}, "WARN"),
                                          ({"truncated": True}, "WARN")])
async def test_new_ids_expose_a_total_that_is_too_small(extra, status):
    normal = page(1, total=1, **extra)
    for larger in (page(1, 2, total=1), page(1, 2, total=2), page(1, 2)):
        result = await check(normal, larger, normal, limit_arg="limit")
        assert result.status == status, result.evidence
        assert "too small" in " ".join(result.evidence)


async def test_own_total_needs_an_independent_check():
    normal = page(1, total=1)
    result = await check(normal, normal)
    assert result.status == "CAN'T TELL" and "own total" in result.evidence[-1]
    assert (await check(normal, normal, normal, limit_arg="limit")).status == "PASS"
    assert (await check(page(total=0), page(total=0))).status == "PASS"


async def test_known_limit_a_consistent_lie_still_passes():
    """The server caps and lies every time. Only a known count can expose it."""
    normal = page(1, total=1)
    assert (await check(normal, normal, normal, limit_arg="limit")).status == "PASS"
    result = await check(normal, normal, normal, limit_arg="limit", expected_count=2)
    assert result.status == "FAIL"


async def test_more_ids_than_the_expected_count_is_inconclusive():
    result = await check(page(1), page(1, 2, 3), page(1), limit_arg="limit", expected_count=2)
    assert result.status == "CAN'T TELL"


@pytest.mark.parametrize("failure", [
    CallToolResult(content=[], isError=True), RuntimeError("private"), {"status": "none"},
])
async def test_failed_probe_keeps_other_proof(failure):
    options = {"limit_arg": "limit"}
    result = await check(page(1), failure, page(1), expected_count=2, **options)
    assert result.status == "FAIL" and result.calls == 3
    assert "gave no evidence" in " ".join(result.evidence) and "private" not in repr(result)
    result = await check(page(1, total=2), failure, page(1, total=2), **options)
    assert result.status == "WARN"
    assert (await check(page(1), failure, page(1), **options)).status == "CAN'T TELL"


async def test_skipped_limit_check_is_explained():
    normal = page(*range(100))
    session = Session(normal, normal)
    result = await check_tool(session, "search", approved=True, limit_arg="limit")
    assert result.calls == 2 and "Raise larger_limit" in " ".join(result.evidence)


@pytest.mark.parametrize("options,second", [
    ({"offset_arg": "offset", "arguments": {"offset": 1}}, {"offset": 3}),
    ({"page_arg": "page", "arguments": {"page": 0}}, {"page": 1}),
    ({"page_arg": "page", "first_page": 0}, {"page": 1}),
])
async def test_paging_starts_from_the_given_first_value(options, second):
    session = Session(page(1, 2), page(3), page(1, 2))
    result = await check_tool(session, "search", approved=True, **options)
    assert session.calls[1] == second and result.status == "FAIL"


@pytest.mark.parametrize("options", [
    {"offset_arg": "offset", "arguments": {"offset": 80}},
    {"page_arg": "page", "arguments": {"page": 2}},
    {"cursor_arg": "cursor", "arguments": {"cursor": "later"}},
])
async def test_later_pages_are_rejected_before_calls(options):
    session = Session()
    with pytest.raises(ValueError, match="first page"):
        await check_tool(session, "search", approved=True, **options)
    assert session.calls == []


async def test_continuation_hint_conflicts_with_a_matching_count():
    for fields in ({"truncated": True}, {"nextCursor": "t"}):
        normal = page(1, **fields)
        assert (await check(normal, normal, expected_count=1)).status == "CAN'T TELL"


async def test_warning_that_disappears_on_repeat_is_unreliable():
    result = await check(page(1, truncated=True), page(1), expected_count=2)
    assert result.status == "CAN'T TELL" and "changed" in result.evidence[-1]


@pytest.mark.parametrize("message,status", [
    ("Partial data", "WARN"), ("Showing 2-2 of 2", "PASS"),
])
async def test_plain_message_field_is_read(message, status):
    normal = page(1, message=message)
    assert (await check(normal, normal, expected_count=2)).status == status


@pytest.mark.parametrize("name,value,status", [
    ("list_truncated", True, "PASS"), ("resultsTruncated", True, "PASS"),
    ("list_truncated", False, "FAIL"), ("untruncated_name", True, "FAIL"),
])
async def test_longer_flag_names_are_read(name, value, status):
    normal = page(1, **{name: value})
    assert (await check(normal, normal, expected_count=2)).status == status


async def test_longer_flag_name_inside_metadata_is_weak():
    normal = page(1, metadata={"list_truncated": True})
    assert (await check(normal, normal, expected_count=2)).status == "WARN"


async def test_json_text_wrapped_by_the_python_sdk_is_read():
    normal = {"result": '[{"id": 1}]'}
    assert (await check(normal, normal, expected_count=2)).status == "FAIL"
    normal = {"result": '{"items": [{"id": 1}], "truncated": true}'}
    assert (await check(normal, normal, expected_count=2)).status == "PASS"


async def test_a_reply_wrapped_by_the_python_sdk_is_read():
    # Sugar 3.11.4 sends its task list this way.
    normal = {"result": {"success": True, "tasks": [{"id": 1}], "count": 1}}
    more = {"result": {"success": True, "tasks": [{"id": 1}, {"id": 2}], "count": 2}}
    result = await check(normal, more, normal, limit_arg="limit")
    assert result.status == "FAIL"
    normal["result"]["truncated"] = True
    result = await check(normal, more, normal, limit_arg="limit")
    assert result.status == "PASS"


@pytest.mark.parametrize("value", ["plain text", "42", 7, None, {"status": "ready"}])
async def test_a_wrapped_value_that_is_not_a_list_is_skipped(value):
    assert (await check({"result": value})).status == "SKIP"


@pytest.mark.parametrize("total,expected,status", [
    (1, 2, "FAIL"),  # The total is only the page length.
    (2, 3, "CAN'T TELL"),  # Two unrelated counts. Neither can be trusted.
    (3, 2, "CAN'T TELL"),
])
async def test_known_count_overrules_a_page_length_total(total, expected, status):
    normal = page(1, total=total)
    assert (await check(normal, normal, expected_count=expected)).status == status


async def test_a_result_field_beside_other_fields_is_not_unwrapped():
    normal = page(1, result='[{"id": 5}, {"id": 6}]', total=2)
    assert (await check(normal, normal)).status == "WARN"


async def test_cross_check_runs_before_the_repeat_and_keeps_other_inputs():
    normal = page(1, 2)
    session = Session(normal, page(1, 2), page(), page(3), normal)
    result = await check_tool(
        session, "search", approved=True, arguments={"q": "x"}, limit_arg="limit",
        offset_arg="offset", cross_check={"tag": "a"},
    )
    assert session.calls == [{"q": "x"}, {"q": "x", "limit": 100}, {"q": "x", "offset": 2},
                             {"q": "x", "tag": "a"}, {"q": "x"}]
    assert result.status == "FAIL" and result.calls == 5
    assert result.item_counts["cross"] == 1


@pytest.mark.parametrize("normal,cross,status", [
    (page(1, 2), page(2, 3), "FAIL"),
    (page(1, 2, truncated=True), page(3), "PASS"),
    (page(1, 2, total=2), page(3, total=1), "FAIL"),  # Exposes a false total.
    (page(1, 2), page(2), "CAN'T TELL"),  # Nothing new is not proof of a full list.
    (page(1, 2, total=2), page(2, total=1), "CAN'T TELL"),
    (page(1, 2, total=9), page(2, total=1), "WARN"),  # A filtered total is smaller.
    (page(1, 2), page(), "CAN'T TELL"),
    (page(1, 2), {"other": [{"id": 3}]}, "CAN'T TELL"),
    (page(1, 2), RuntimeError("private"), "CAN'T TELL"),
])
async def test_cross_check_verdicts(normal, cross, status):
    result = await check(normal, cross, normal, cross_check={"tag": "a"})
    assert result.status == status and "private" not in repr(result)


async def test_known_limit_a_filter_that_widens_the_list_causes_a_false_fail():
    """The normal list hides archived rows on purpose, but this filter asks for them."""
    complete, archived = page(1, 2), page(3)
    result = await check(complete, archived, complete, cross_check={"status": "archived"})
    assert result.status == "FAIL"
    # A known count exposes the bad filter.
    result = await check(complete, archived, complete, cross_check={"status": "archived"},
                         expected_count=2)
    assert result.status == "CAN'T TELL"


async def test_cross_check_respects_the_call_budget():
    result = await check(page(1), page(1), cross_check={"tag": "a"}, max_calls=2)
    assert result.calls == 2 and "budget prevented the cross check" in " ".join(result.evidence)


@pytest.mark.parametrize("options", [
    {"cross_check": {}}, {"cross_check": {"q": "y"}, "arguments": {"q": "x"}},
    {"cross_check": {"limit": 5}, "limit_arg": "limit"},
    {"cross_check": {"page": 2}, "page_arg": "page"},
    {"cross_check": {"offset": 2}, "offset_arg": "offset"},
    {"cross_check": {"after": "x"}, "cursor_arg": "after"},
])
async def test_cross_check_cannot_replace_other_inputs(options):
    from wholeanswer.config import validate_options
    from wholeanswer.server import SetupError

    session = Session()
    with pytest.raises(ValueError, match="cross-check"):
        await check_tool(session, "search", approved=True, **options)
    assert session.calls == []
    with pytest.raises(SetupError, match="cross-check"):
        validate_options({"approved": True, **options})
