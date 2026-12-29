"""Check the fake servers over stdio, without using WholeAnswer."""

import tomllib
from pathlib import Path

import pytest
from mcp import RequestTimeoutError

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = tomllib.loads((ROOT / "samples" / "expected.toml").read_text("utf-8"))
pytestmark = pytest.mark.anyio


async def call(client, name, **arguments):
    result = await client.call_tool(name, arguments)
    assert not result.is_error
    assert result.structured_content is not None
    return result.structured_content


def ids(data):
    return [item["id"] for item in data["items"]]


async def test_every_tool_has_an_expected_result(honest, broken, tricky):
    for name, client in [("honest", honest), ("broken", broken), ("tricky", tricky)]:
        page = await client.list_tools()
        assert page.next_cursor is None  # Each small sample fits on one page.
        assert {tool.name for tool in page.tools} == set(EXPECTED[name])


async def test_clear_warning_only_when_partial(honest):
    normal = await call(honest, "list_clear")
    assert ids(normal) == list(range(1, 21))
    assert normal["total"] == 90
    assert normal["truncated"] is True
    assert "20 of 90" in normal["warning"]

    full = await call(honest, "list_clear", limit=100)
    assert ids(full) == list(range(1, 91))
    assert full["total"] == 90
    assert full["truncated"] is False
    assert "warning" not in full


async def test_exactly_twenty_real_items(honest):
    normal = await call(honest, "list_twenty")
    assert len(normal["items"]) == normal["total"] == 20
    assert await call(honest, "list_twenty", limit=100) == normal


async def test_empty_list(honest):
    assert await call(honest, "list_empty") == {"items": [], "total": 0}


async def test_non_list(honest):
    assert await call(honest, "get_status") == {"result": "ready"}


async def test_larger_limit_finds_silent_omissions(broken):
    normal = await call(broken, "list_silent")
    assert set(normal) == {"items"}
    assert ids(normal) == list(range(1, 21))
    assert ids(await call(broken, "list_silent", limit=100)) == list(range(1, 91))


async def test_next_page_has_new_ids(broken):
    first = await call(broken, "list_by_offset")
    second = await call(broken, "list_by_offset", offset=20)
    assert set(first) == {"items"}
    assert ids(first) == list(range(1, 21))
    assert ids(second) == list(range(21, 41))


async def test_only_an_external_count_can_reveal_the_gap(broken):
    result = await call(broken, "list_known_count")
    assert set(result) == {"items"}
    assert len(result["items"]) == 20


async def test_total_is_the_only_clue(broken):
    result = await call(broken, "list_total_only")
    assert set(result) == {"items", "total"}
    assert len(result["items"]) == 20
    assert result["total"] == 90


async def test_buried_warning(broken):
    result = await call(broken, "list_buried")
    assert set(result) == {"items", "metadata"}
    assert len(result["items"]) == 20
    assert result["metadata"]["pagination"] == {
        "total": 90, "warning": "Incomplete list."
    }


async def test_hidden_maximum(tricky):
    normal = await call(tricky, "list_capped")
    assert set(normal) == {"items"}
    assert len(normal["items"]) == 20
    assert await call(tricky, "list_capped", limit=100) == normal
    assert len((await call(tricky, "list_capped", limit=5))["items"]) == 5


async def test_repeated_page(tricky):
    first = await call(tricky, "list_repeated")
    assert len(first["items"]) == 20
    assert await call(tricky, "list_repeated", offset=20) == first


async def test_same_count_but_different_ids(tricky):
    first = await call(tricky, "list_changing")
    larger = await call(tricky, "list_changing", limit=100)
    last = await call(tricky, "list_changing")
    assert len(larger["items"]) == 90
    assert len(first["items"]) == len(last["items"]) == 20
    assert set(ids(first)) != set(ids(last))


async def test_added_samples_really_are_partial(messy):
    """Check the ground truth in expected_added.toml without the detector."""
    page = await messy.list_tools()
    expected = tomllib.loads((ROOT / "samples" / "expected_added.toml").read_text("utf-8"))
    assert {tool.name for tool in page.tools} == set(expected["messy"])
    for name in expected["messy"]:
        assert len((await call(messy, name))["items"]) in (20, 45)
    assert (await call(messy, "list_wrong_total"))["total"] == 20
    assert len((await call(messy, "list_wrong_total", limit=100))["items"]) == 90
    assert (await messy.call_tool("list_strict_limit", {"limit": 100})).is_error
    notice = await messy.call_tool("list_text_notice", {})
    assert notice.content[0].text.startswith("[TRUNCATED]")


async def test_tool_error(tricky):
    result = await tricky.call_tool("list_error", {})
    assert result.is_error
    assert "Sample source unavailable" in result.content[0].text


async def test_slow_reply_times_out_but_can_finish(tricky):
    with pytest.raises(RequestTimeoutError):
        await tricky.call_tool("list_slow", {}, read_timeout_seconds=1)

    # With the usual ten-second test timeout the same sample can finish.
    result = await call(tricky, "list_slow")
    assert len(result["items"]) == result["total"] == 90


async def test_unapproved_tool_advertises_read_only_hint(tricky):
    # Check the label without ever running this tool.
    page = await tricky.list_tools()
    tool = next(tool for tool in page.tools if tool.name == "list_unapproved")
    assert tool.annotations.read_only_hint is True
