"""Exercise the installed command against our local sample servers."""

import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Outside a virtual environment, Windows keeps commands in a separate Scripts folder.
CLI = Path(sysconfig.get_path("scripts"), "wholeanswer.exe" if sys.platform == "win32" else "wholeanswer")


def cli(*args, code=0, cwd=ROOT, env=None):
    result = subprocess.run(
        [CLI, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == code, (result.stdout, result.stderr)
    return result.stdout + result.stderr


def test_disabled_then_approved(tmp_path):
    config = tmp_path / "local server.toml"
    output = cli("discover", "-o", config, "--", "python", "-m", "samples.broken")
    assert "Found 5 tools. No tools called." in output
    text = config.read_text(encoding="utf-8")
    tools = tomllib.loads(text)["tools"]
    assert all(settings["approved"] is False for settings in tools.values())
    assert tools["list_silent"]["limit_arg"] == "limit"
    assert tools["list_by_offset"]["offset_arg"] == "offset"

    disabled = cli("test", config)
    assert disabled.count("(0 calls)") == 5
    assert "No tools tested" in disabled

    for name in ("list_silent", "list_total_only"):
        header = f'[tools."{name}"]\n'
        text = text.replace(header + "approved = false", header + "approved = true")
    config.write_text(text, encoding="utf-8")
    folder = tmp_path / "sample reports"
    output = cli("test", config, "--report-dir", folder, code=1)
    data = json.loads((folder / "wholeanswer.json").read_text(encoding="utf-8"))
    assert data["counts"] == {"FAIL": 1, "WARN": 1, "SKIP": 3, "PASS": 0, "CAN'T TELL": 0}
    assert data["tools"] == 5 and data["calls"] == 5
    html = (folder / "wholeanswer.html").read_text(encoding="utf-8")
    assert html.count("<details") == 5 and "70 new IDs" in html
    assert "FAIL  list_silent" in output and "70 new IDs" in output
    assert "WARN  list_total_only" in output
    assert output.count("Suggested fix") == 2
    assert output.count("(0 calls)") == 3

    cli("discover", "-o", config, "--", "python", "-m", "samples.honest", code=2)
    assert config.read_text(encoding="utf-8") == text


def test_server_change_and_unknown_approvals_are_rejected(tmp_path):
    config = tmp_path / "server.toml"
    cli("discover", "-o", config, "--", "python", "-m", "samples.honest")
    text = config.read_text(encoding="utf-8").replace("approved = false", "approved = true")
    config.write_text(text.replace("samples.honest", "samples.broken"), encoding="utf-8")
    assert "changed" in cli("test", config, code=2)

    config.write_text(text + "\n[tools.missing]\napproved = true\n", encoding="utf-8")
    output = cli("test", config, code=2)
    assert "missing" in output and "PASS" not in output


def test_custom_arguments_and_errors_stay_private(tmp_path):
    config = tmp_path / "private.toml"
    fake_value = "never-echo-this-fixture"
    command = ["--", "python", "-m", "samples.honest", "--option", fake_value]
    out = cli("discover", "-o", config, *command)
    text = config.read_text(encoding="utf-8")
    assert fake_value not in text + out
    assert "Custom arguments omitted" in out
    assert "No tools tested" in cli("test", config, *command)
    assert fake_value not in cli("test", config, "--bad-flag", fake_value, code=2)
    config.write_text("password = " + fake_value, encoding="utf-8")
    assert fake_value not in cli("test", config, code=2)


def test_tricky_server_has_no_false_pass_or_server_error_text(tmp_path):
    config = tmp_path / "tricky.toml"
    cli("discover", "-o", config, "--", "python", "-m", "samples.tricky")
    text = config.read_text(encoding="utf-8").replace("timeout = 5", "timeout = 1")
    for name in ("list_capped", "list_repeated", "list_changing", "list_error", "list_slow"):
        header = f'[tools."{name}"]\n'
        text = text.replace(header + "approved = false", header + "approved = true")
    config.write_text(text, encoding="utf-8")
    folder = tmp_path / "tricky"
    output = cli("test", config, "--report-dir", folder)
    for path in folder.iterdir():
        saved = path.read_text(encoding="utf-8")
        assert "Sample source unavailable" not in saved
        assert "Example 1" not in saved
    assert "CAN'T TELL 5  SKIP 1" in output
    assert output.count("CAN'T TELL  list_") == 5
    data = json.loads((folder / "wholeanswer.json").read_text(encoding="utf-8"))
    assert data["counts"]["CAN'T TELL"] == 5
    assert sum(row["status"] == "CAN'T TELL" for row in data["results"]) == 5
    assert "SKIP  list_unapproved  (0 calls)" in output
    assert "timed out" in output and "PASS" not in output
    assert "Sample source unavailable" not in output


def test_config_works_from_a_copy_in_another_folder(tmp_path):
    """A committed config must work on a CI machine with different paths."""
    config = tmp_path / "wholeanswer.toml"
    cli("discover", "-o", config, "--", "python", "-m", "samples.broken")
    text = config.read_text(encoding="utf-8")
    assert 'command = ["python", "-m", "samples.broken"]' in text
    assert str(ROOT) not in text and str(Path(sys.executable).parent) not in text
    header = '[tools."list_silent"]\n'
    config.write_text(text.replace(header + "approved = false", header + "approved = true"), "utf-8")
    shutil.copytree(ROOT / "samples", tmp_path / "samples", ignore=shutil.ignore_patterns("__pycache__"))
    assert "FAIL  list_silent" in cli("test", "wholeanswer.toml", cwd=tmp_path, code=1)


def test_chosen_environment_variable_reaches_the_server(tmp_path):
    (tmp_path / "needs_env.py").write_text("""
import os
from mcp.server import MCPServer
server = MCPServer("env")
@server.tool()
def list_rows() -> dict:
    return {"items": [{"id": 1}] if os.environ.get("SAMPLE_TOKEN") else []}
server.run(transport="stdio")
""", encoding="utf-8")
    env = {**os.environ, "SAMPLE_TOKEN": "never-print-this"}
    run = {"cwd": tmp_path, "env": env}
    cli("discover", "--env", "SAMPLE_TOKEN", "--", "python", "needs_env.py", **run)
    config = tmp_path / "wholeanswer.toml"
    text = config.read_text(encoding="utf-8").replace("approved = false", "approved = true\nexpected_count = 1")
    config.write_text(text, encoding="utf-8")
    output = cli("test", "wholeanswer.toml", "--strict", **run)
    assert "PASS  list_rows" in output and "never-print-this" not in output + text


def test_version_and_a_server_that_does_not_start(tmp_path):
    assert cli("--version").startswith("wholeanswer 0.")
    output = cli("discover", "-o", tmp_path / "x.toml", "--", "python", "-m", "no_such_server", code=2)
    assert "Could not connect to the server" in output
