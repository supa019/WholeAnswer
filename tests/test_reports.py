"""Check that reports describe evidence without storing server data."""

import json
from html import escape

import pytest
from mcp.types import CallToolResult, TextContent

from samples.demo import run_demo
from samples.site import HOME, LABEL, PAGES, build
from wholeanswer import report
from wholeanswer.cli import main
from wholeanswer.detector import Result, check_tool


def test_all_statuses_have_the_same_evidence_across_formats(tmp_path):
    results = {}
    for i, status in enumerate(("PASS", "WARN", "FAIL", "CAN'T TELL", "SKIP")):
        fix = f"Fix {i}" if status in ("FAIL", "WARN") else None
        results[f"tool_{i}"] = Result(status, (f"Reason {i}",), 0 if status == "SKIP" else 2, fix)
    data = report.make_report(results)
    report.save(data, tmp_path)
    html = (tmp_path / "wholeanswer.html").read_text(encoding="utf-8")
    terminal = report.terminal(data)
    assert json.loads((tmp_path / "wholeanswer.json").read_text(encoding="utf-8")) == data
    assert data["tools"] == 5 and data["calls"] == 8
    assert list(data["counts"].values()) == [1] * 5
    assert html.index("tool_2") < html.index("tool_0")
    for name, result in results.items():
        assert f"{result.status}  {name}" in terminal
        assert escape(result.status) in html and name in html
        for fact in result.evidence:
            assert fact in html and fact in terminal
        if result.fix:
            assert result.fix in html and result.fix in terminal


def test_every_dynamic_html_field_is_escaped():
    hostile = """</style><script>alert("x")</script><img src='x'>&"""
    row = Result("FAIL", (hostile,), 2, hostile)
    html = report.html_report(report.make_report({hostile: row}))
    assert html.count(escape(hostile)) == 3
    assert "<script" not in html and "<img" not in html
    assert "default-src 'none'" in html
    assert "<link" not in html and "https://" not in html


@pytest.mark.anyio
async def test_private_data_never_reaches_any_format(tmp_path):
    class PrivateSession:
        async def call_tool(self, name, arguments, read_timeout_seconds):
            if name == "error":
                return CallToolResult(
                    isError=True, content=[TextContent(type="text", text="private-error")]
                )
            return CallToolResult(content=[], structuredContent={
                "items": [{"id": "private-id", "password": "private-value"}],
                "nextCursor": "private-cursor", "message": "private-message", "total": 3,
            })

    results = {}
    for name in ("records", "error"):
        results[name] = await check_tool(
            PrivateSession(), name, approved=True, arguments={"token": "private-argument"},
        )
    data = report.make_report(results)
    assert data["results"][0]["item_counts"] == {"normal": 1, "repeat": 1, "reported_total": 3}
    report.save(data, tmp_path)
    assert "private-" not in report.terminal(data)
    for path in tmp_path.iterdir():
        assert "private-" not in path.read_text(encoding="utf-8")


def test_empty_run_cannot_look_like_a_pass():
    data = report.make_report({})
    assert "No tools tested" in report.terminal(data)
    assert "No tools tested" in report.html_report(data)
    assert data["calls"] == data["counts"]["PASS"] == 0


@pytest.mark.parametrize("name", ["wholeanswer.html", "wholeanswer.json"])
def test_output_cannot_overwrite_input_config(tmp_path, name, capsys):
    path = tmp_path / name
    path.write_text("untouched")
    assert main(["test", str(path), "--report-dir", str(tmp_path)]) == 2
    assert path.read_text() == "untouched"
    assert "separate" in capsys.readouterr().err


def test_site_copies_only_gain_a_home_link(tmp_path):
    page = report.html_report(report.make_report({}))
    for source in PAGES:
        (tmp_path / source).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / source).write_text(page, encoding="utf-8")
    (tmp_path / "docs").mkdir()
    build(tmp_path)
    for name in PAGES.values():
        assert (tmp_path / "docs" / name).read_text("utf-8").replace(HOME, LABEL) == page


def test_demo_verifies_both_real_runs(tmp_path, capsys):
    run_demo(tmp_path)
    output = capsys.readouterr().out
    assert output.index("Exit code 1") < output.index("FIX   |") < output.index("Exit code 0")
    for case, expected in (("broken", "FAIL"), ("fixed", "PASS")):
        data = json.loads((tmp_path / case / "wholeanswer.json").read_text(encoding="utf-8"))
        row, = data["results"]
        assert row["status"] == expected and row["calls"] == 3
        assert row["item_counts"]["normal"] == row["item_counts"]["repeat"] == 20
        assert row["item_counts"]["higher_limit"] == 90
        assert "Example 1" not in (tmp_path / case / "wholeanswer.html").read_text(encoding="utf-8")
    comparison = (tmp_path / "demo.html").read_text(encoding="utf-8")
    assert "20 shown" in comparison and "70 more records" in comparison
    assert "Before the fix" in comparison and "After the fix" in comparison


def test_output_failure_is_a_setup_error(tmp_path, monkeypatch, capsys):
    async def mock_run(*args):
        return {"simple": Result("PASS", ("Counts matched.",), 2)}

    monkeypatch.setattr("wholeanswer.cli.run_checks", mock_run)
    monkeypatch.setattr("wholeanswer.cli.load_config", lambda *args: ())
    occupied = tmp_path / "occupied"
    occupied.write_text("unchanged")
    assert main(["test", "config.toml", "--report-dir", str(occupied)]) == 2
    assert "Could not save reports" in capsys.readouterr().err
    assert occupied.read_text() == "unchanged"
