"""Compare live local MCP responses with the independent answer keys."""

import tomllib
from pathlib import Path

import pytest

from wholeanswer.cli import schema_hints
from wholeanswer.detector import check_tool
from wholeanswer.server import catalogue

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def read(name):
    return tomllib.loads((SAMPLES / name).read_text("utf-8"))


EXPECTED = read("expected.toml") | read("expected_added.toml")

# Only the inputs a user would supply. New tools are never approved by default.
APPROVALS = read("approvals.toml")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "server,name",
    [(server, name) for server, tools in EXPECTED.items() for name in tools],
)
async def test_sample_verdict(server, name, honest, broken, tricky, messy):
    client = {"honest": honest, "broken": broken, "tricky": tricky, "messy": messy}[server]
    options = APPROVALS[server].get(name, {})
    tool = (await catalogue(client))[name]
    options = schema_hints(tool.input_schema, options)
    result = await check_tool(client.session, name, timeout=1, **options)
    assert result.status == EXPECTED[server][name]["status"], result.evidence
    assert result.evidence
    assert bool(result.fix) == (result.status in {"WARN", "FAIL"})
    assert result.calls <= 4
    if not options.get("approved"):
        assert result.calls == 0
