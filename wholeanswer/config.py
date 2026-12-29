"""Create disabled starter files and load explicit approvals."""

import hashlib
import json
import math
import re
import tomllib
from pathlib import Path

from .server import SetupError, executable, suggestions


def target_for(command, url):
    if url is not None:
        if command or not isinstance(url, str) or not re.fullmatch(
            r"http://(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?/(?:mcp/?)?", url
        ):
            raise SetupError("Use a local HTTP URL such as http://127.0.0.1:8000/mcp.")
        return url.replace("localhost", "127.0.0.1")
    if not isinstance(command, list) or not command or not all(
        isinstance(word, str) and word for word in command
    ):
        raise SetupError("Supply the server command after -- or use --url.")
    executable(command[0])  # Fail early, but keep the portable name.
    return command


def identity(target):
    """Catch an accidental switch of server. This cannot establish trust."""
    return hashlib.sha256(json.dumps(target).encode()).hexdigest()


def check_env(names):
    if not isinstance(names, list) or not all(
        isinstance(name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) for name in names
    ):
        raise SetupError("List environment variable names only, never their values.")
    return names


def simple_command(command):
    """Only persist the executable and common script or module locations."""
    if len(command) == 1:
        return True
    if len(command) == 2:
        return command[1].endswith(".py") and Path(command[1]).is_file()
    return (len(command) == 3 and command[1] == "-m"
            and all(part.isidentifier() for part in command[2].split(".")))


def starter(target, tools, env=()):
    lines = [
        "# Review the server and each tool before enabling it. Keep secrets out.",
        "# Run test from the folder where the server command works.",
        f'server_id = "{identity(target)}"',
    ]
    if isinstance(target, str):
        lines.append(f"url = {json.dumps(target)}")
    elif simple_command(target):
        lines.append(f"command = {json.dumps(target, ensure_ascii=False)}")
    else:
        # Custom arguments could be sensitive. Never copy them into the file.
        lines.append("# Repeat the same server command after -- when running test.")

    if env:
        lines.append(f"env = {json.dumps(list(env))}  # Names only. Values stay in your shell.")
    lines += [
        "timeout = 5", "max_calls = 5", "",
        "# Optional settings go on separate lines under the relevant tool.",
        '# arguments = {}',
        '# id_key = "id"',
        '# expected_count = 90  # Only when you know the true count.',
        '# larger_limit = 100',
        '# cross_check = { category = "books" }  # A filter that only narrows the same list.',
        "# Check suggested field names before changing approved to true.",
        "[tools]",
    ]
    for name, tool in tools.items():
        likely, options = suggestions(tool)
        lines += ["", "# Likely list" if likely else "# List output uncertain",
                  f'[tools."{name}"]', "approved = false"]
        for key, value in options.items():
            lines.append(f'{key} = "{value}"')
    return "\n".join(lines) + "\n"


def validate_options(options):
    if not isinstance(options, dict) or type(options.get("approved", False)) is not bool:
        raise SetupError("Each tool needs a true or false approval.")
    fields = {"id_key", "items_key", "limit_arg", "offset_arg", "page_arg", "cursor_arg"}
    if options.keys() - fields - {"approved", "arguments", "expected_count", "larger_limit",
                               "cross_check"}:
        raise SetupError("Unknown tool setting. Check the starter file.")
    for key in fields & options.keys():
        if not isinstance(options[key], str) or not options[key].strip():
            raise SetupError("Field names must be nonempty strings.")
    arguments = options.get("arguments", {})
    cross_check = options.get("cross_check", {})
    if not isinstance(arguments, dict) or not isinstance(cross_check, dict):
        raise SetupError("Tool arguments must be a table.")
    try:
        json.dumps([arguments, cross_check], allow_nan=False)
    except (TypeError, ValueError):
        raise SetupError("Tool arguments must be JSON compatible.") from None
    for key in ("expected_count", "larger_limit"):
        if key in options and (type(options[key]) is not int or options[key] < 0):
            raise SetupError("Counts and limits must be nonnegative integers.")
    if options.get("larger_limit") == 0:
        raise SetupError("Use a positive higher limit.")
    controls = {options.get(k) for k in ("limit_arg", "offset_arg", "page_arg", "cursor_arg")}
    if "cross_check" in options and (
            not cross_check or cross_check.keys() & (arguments.keys() | controls)):
        raise SetupError("A cross-check must add a filter and leave other inputs alone.")
    paging = [options[k] for k in ("offset_arg", "page_arg", "cursor_arg") if k in options]
    if len(paging) > 1 or options.get("limit_arg") in paging:
        raise SetupError("Use a single paging method, separate from the limit.")
    for key in ("limit_arg", "offset_arg", "page_arg"):
        value = arguments.get(options.get(key), 0)
        if type(value) is not int or value < 0:
            raise SetupError("Limit, offset and page must be nonnegative integers.")
    starts = [arguments.get(options.get(key), 0) for key in ("offset_arg", "page_arg")]
    if max(starts) > 1 or options.get("cursor_arg") in arguments:
        raise SetupError("Start from the first page. A later page is always partial.")


def load_config(path: Path, command):
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise SetupError("Cannot read the config. Check the path and TOML syntax.") from None
    if config.keys() - {"url", "command", "server_id", "tools", "timeout", "max_calls", "env"}:
        raise SetupError("Unknown config setting. Check the starter file.")
    if command and ("command" in config or "url" in config):
        raise SetupError("The config already specifies a server.")
    target = target_for(config.get("command", command), config.get("url"))
    if config.get("server_id") != identity(target):
        raise SetupError("Server command or URL changed. Run discovery again.")

    timeout = config.get("timeout", 5)
    budget = config.get("max_calls", 5)
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise SetupError("Timeout must be a positive number of seconds.")
    if type(budget) is not int or not 2 <= budget <= 5:
        raise SetupError("Use a maximum of 2 to 5 calls per tool.")
    settings = config.get("tools")
    if not isinstance(settings, dict):
        raise SetupError("Missing tools table. Run discovery first.")
    for options in settings.values():
        validate_options(options)
    return target, settings, timeout, budget, check_env(config.get("env", []))
