"""Check catalogue pagination and config validation without starting a server."""

import tomllib
from types import SimpleNamespace

import pytest
from mcp.types import Tool, ToolAnnotations

from wholeanswer.cli import exit_code, schema_hints
from wholeanswer.config import check_env, starter, target_for, validate_options
from wholeanswer.server import SetupError, catalogue, selected_env, suggestions


class Catalogue:
    def __init__(self, pages):
        self.pages = iter(pages)
        self.cursors = []

    async def list_tools(self, cursor):
        self.cursors.append(cursor)
        name, token = next(self.pages)
        tool = Tool(name=name, inputSchema={"type": "object"})
        return SimpleNamespace(tools=[tool], next_cursor=token)

    async def call_tool(self, *args, **kwargs):
        pytest.fail("Discovery called a tool")


@pytest.mark.anyio
async def test_discovery_follows_empty_cursor_and_last_page():
    client = Catalogue([("one", ""), ("two", "next"), ("three", None)])
    assert list(await catalogue(client)) == ["one", "two", "three"]
    assert client.cursors == [None, "", "next"]


@pytest.mark.anyio
@pytest.mark.parametrize("pages", [
    [("a", "repeat"), ("b", "repeat")],
    [("a", "next"), ("a", None)],
    [("unsafe\nname", None)],
    [(f"tool{i}", str(i)) for i in range(100)],
])
async def test_discovery_rejects_incomplete_or_ambiguous_catalogues(pages):
    with pytest.raises(SetupError):
        await catalogue(Catalogue(pages))


@pytest.mark.anyio
async def test_discovery_timeout(monkeypatch):
    import asyncio

    class Slow:
        async def list_tools(self, cursor):
            await asyncio.sleep(1)

    monkeypatch.setattr("wholeanswer.server.STARTUP_TIMEOUT", 0.01)
    with pytest.raises(TimeoutError):
        await catalogue(Slow())


def test_hints_are_not_approvals_or_default_arguments():
    tool = Tool(
        name="books.search", description="private-description",
        inputSchema={"properties": {"pageSize": {}, "cursor": {},
                                    "query": {"default": "private-term"}}},
        outputSchema={"properties": {"items": {"type": "array"}}},
        annotations=ToolAnnotations(read_only_hint=True),
    )
    text = starter(["local"], {tool.name: tool})
    assert "private" not in text
    assert tomllib.loads(text)["tools"]["books.search"] == {
        "approved": False, "limit_arg": "pageSize", "cursor_arg": "cursor",
        "items_key": "items",
    }


def test_any_array_output_is_a_hint():
    tool = Tool(name="books", inputSchema={}, outputSchema={"type": "array"})
    assert suggestions(tool) == (True, {})


@pytest.mark.parametrize("options", [
    {"approved": 1}, {"approved": "false"}, {"approve": True},
    {"arguments": ["bad"]}, {"id_key": ""}, {"expected_count": True},
    {"page_arg": "page", "cursor_arg": "cursor"}, {"larger_limit": 0},
    {"arguments": {"offset": -1}, "offset_arg": "offset"},
    {"arguments": {"offset": 80}, "offset_arg": "offset"},
    {"arguments": {"cursor": "x"}, "cursor_arg": "cursor"},
])
def test_invalid_settings_are_rejected(options):
    with pytest.raises(SetupError):
        validate_options(options)


@pytest.mark.parametrize("url", [
    "https://example.org/mcp", "http://127.0.0.1.example.org/mcp",
    "http://127.0.0.1/mcp?access_token=fake", "http://user:pass@localhost/mcp",
    "http://localhost@external.invalid/mcp", "http://192.168.1.5/mcp",
])
def test_reject_remote_or_credential_urls(url):
    with pytest.raises(SetupError):
        target_for([], url)


@pytest.mark.parametrize("change", [
    "max_calls = 1", "max_calls = 6", "timeout = nan", "timeout = 0", "max_call = 3",
])
def test_reject_invalid_limits_before_launch(tmp_path, change):
    from wholeanswer.config import load_config

    target = target_for(["python", "-m", "samples.honest"], None)
    path = tmp_path / "config.toml"
    text = starter(target, {})
    original = "timeout = 5" if change.startswith("timeout") else "max_calls = 5"
    path.write_text(text.replace(original, change), encoding="utf-8")
    with pytest.raises(SetupError):
        load_config(path, [])


def test_schema_bounds_improve_the_probe():
    schema = {"properties": {"limit": {"maximum": 50}, "page": {"default": 0}, "odd": True}}
    assert schema_hints(schema, {"limit_arg": "limit"})["larger_limit"] == 50
    assert schema_hints(schema, {"limit_arg": "limit", "larger_limit": 30})["larger_limit"] == 30
    assert schema_hints(schema, {"page_arg": "page"})["first_page"] == 0
    assert schema_hints(schema, {"limit_arg": "odd"}) == {"limit_arg": "odd"}


@pytest.mark.parametrize("statuses,normal,strict", [
    (["PASS"], 0, 0), (["PASS", "CAN'T TELL"], 0, 1), (["WARN"], 0, 1), (["FAIL"], 1, 1), ([], 0, 1),
])
def test_strict_mode_never_accepts_uncertainty(statuses, normal, strict):
    rows = [{"status": s, "calls": 2} for s in statuses] + [{"status": "SKIP", "calls": 0}]
    assert exit_code({"results": rows}, False) == normal
    assert exit_code({"results": rows}, True) == strict


def test_environment_values_stay_out_of_the_config(monkeypatch):
    monkeypatch.setenv("SAMPLE_TOKEN", "private-value")
    text = starter(["local"], {}, check_env(["SAMPLE_TOKEN"]))
    assert tomllib.loads(text)["env"] == ["SAMPLE_TOKEN"] and "private-value" not in text
    assert selected_env(["SAMPLE_TOKEN"]) == {"SAMPLE_TOKEN": "private-value"}
    monkeypatch.delenv("SAMPLE_TOKEN")
    with pytest.raises(SetupError, match="SAMPLE_TOKEN"):
        selected_env(["SAMPLE_TOKEN"])
    for bad in ("TOKEN", ["TOKEN=secret"], [1]):
        with pytest.raises(SetupError):
            check_env(bad)
