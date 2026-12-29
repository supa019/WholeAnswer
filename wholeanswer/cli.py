"""WholeAnswer command line. Run wholeanswer --help for both commands."""

import argparse
import asyncio
import logging
import sys
from importlib.metadata import version
from pathlib import Path

from . import report
from .config import check_env, load_config, simple_command, starter, target_for
from .detector import check_tool
from .server import SetupError, catalogue, connect, suggestions


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors can echo arbitrary command arguments.
        self.exit(2, "Invalid arguments. Run wholeanswer --help for examples.\n")


def parse_args(argv):
    parser = Parser(
        prog="wholeanswer",
        description="Check whether local MCP tools disclose incomplete lists.",
        epilog="Only run trusted server commands and configs. Never pass credentials.",
    )
    parser.add_argument("--version", action="version",
                        version=f"wholeanswer {version('wholeanswer')}")
    commands = parser.add_subparsers(dest="action", required=True)
    discover = commands.add_parser(
        "discover", help="list tools and create a disabled starter config",
        usage="wholeanswer discover [-o FILE] [--env NAME] (--url URL | -- COMMAND ...)",
        epilog="Example: wholeanswer discover -- python -m samples.honest",
    )
    discover.add_argument("-o", "--output", type=Path, default=Path("wholeanswer.toml"))
    discover.add_argument("--url", help="local Streamable HTTP endpoint")
    discover.add_argument("--env", action="append", default=[], metavar="NAME",
                          help="pass this environment variable to the server, repeatable")
    test = commands.add_parser(
        "test", help="check explicitly approved tools from a local config",
        usage="wholeanswer test FILE [--strict] [--report-dir DIR] [-- COMMAND ...]",
        epilog="Exit 1 for a FAIL, 2 for setup errors, 0 otherwise. See --strict.",
    )
    test.add_argument("config", type=Path)
    test.add_argument("--report-dir", type=Path, metavar="DIR",
                      help="write or replace wholeanswer.json and wholeanswer.html in DIR")
    test.add_argument("--strict", action="store_true",
                      help="also exit 1 unless every approved tool gets PASS")
    if "--" in argv:
        split = argv.index("--")
        if split == len(argv) - 1:
            parser.error("Missing server command.")
        return parser.parse_args(argv[:split]), argv[split + 1:]
    return parser.parse_args(argv), []


async def discover(target, output, env):
    if output.exists():
        raise SetupError("Config already exists. Use -o to choose a new file.")
    async with connect(target, env) as client:
        tools = await catalogue(client)
    content = starter(target, tools, env)
    try:
        with output.open("x", encoding="utf-8") as file:
            file.write(content)
    except OSError:
        raise SetupError("Cannot create the config. Choose a new file with -o.") from None
    for name, tool in tools.items():
        likely, _ = suggestions(tool)
        print(name, "-", "likely list" if likely else "list output uncertain")
    print(f"Found {len(tools)} tools. No tools called. All approvals are off.")
    print("Starter config created. Review it before setting approved = true.")
    if isinstance(target, list) and not simple_command(target):
        print("Custom arguments omitted. Repeat the command after -- when running test.")
    return 0


def schema_hints(schema, options):
    """Use published bounds to avoid an avoidable error or a skipped page."""
    hints = dict(options)
    fields = {key: spec for key, spec in schema.get("properties", {}).items()
              if isinstance(spec, dict)}
    maximum = fields.get(options.get("limit_arg"), {}).get("maximum")
    if type(maximum) is int and maximum > 0:
        hints["larger_limit"] = min(options.get("larger_limit", 100), maximum)
    if fields.get(options.get("page_arg"), {}).get("default") == 0:
        hints["first_page"] = 0
    return hints


def exit_code(data, strict):
    """Strict mode treats anything short of a verified PASS as a failure."""
    tested = [row["status"] for row in data["results"] if row["calls"]]
    if strict:
        return int(not tested or any(status != "PASS" for status in tested))
    return int("FAIL" in tested)


async def run_checks(target, settings, timeout, budget, env=None):
    results = {}
    async with connect(target, env) as client:
        tools = await catalogue(client)
        for name, options in settings.items():
            if not options.get("approved"):
                continue
            if name not in tools:
                raise SetupError("An approved tool is missing. Run discovery again.")
            schema = tools[name].input_schema
            params = set(options.get("arguments", {}))
            if not set(schema.get("required", [])).issubset(params):
                raise SetupError(f"Set the required arguments for {name} in the config.")
            for key in ("limit_arg", "page_arg", "cursor_arg", "offset_arg"):
                if key in options and options[key] not in schema.get("properties", {}):
                    raise SetupError(f"Check the paging and limit fields for {name}.")
            # Some servers ignore unknown inputs, which would make the check useless.
            if not options.get("cross_check", {}).keys() <= schema.get("properties", {}).keys():
                raise SetupError(f"Check the cross-check fields for {name}.")

        for name in tools:
            results[name] = await check_tool(
                client.session, name, timeout=timeout, max_calls=budget,
                **schema_hints(tools[name].input_schema, settings.get(name, {})),
            )
    return results


async def run(args, command):
    if args.action == "discover":
        return await discover(target_for(command, args.url), args.output, check_env(args.env))

    if args.report_dir:
        for filename in ("wholeanswer.json", "wholeanswer.html"):
            if (args.report_dir / filename).resolve() == args.config.resolve():
                raise SetupError("Choose a report directory separate from the config.")
    results = await run_checks(*load_config(args.config, command))
    data = report.make_report(results)
    print(report.terminal(data))
    if args.report_dir:
        try:
            report.save(data, args.report_dir)
        except OSError:
            raise SetupError("Could not save reports. Check the output directory.") from None
        print("\nSaved wholeanswer.json and wholeanswer.html.")
    return exit_code(data, args.strict)


def main(argv=None):
    args, command = parse_args(sys.argv[1:] if argv is None else argv)
    # Keep transport logs and raw server errors out of terminal output.
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        return asyncio.run(run(args, command))
    except Exception as error:
        # MCP background tasks may wrap a single failure in exception groups.
        while isinstance(error, ExceptionGroup) and len(error.exceptions) == 1:
            error = error.exceptions[0]
        if isinstance(error, SetupError):
            print(error, file=sys.stderr)
        elif isinstance(error, TimeoutError):
            print("Server startup or tool discovery timed out.", file=sys.stderr)
        else:
            print("Could not complete the check. Verify the local server and config.", file=sys.stderr)
    finally:
        logging.disable(previous)
    return 2
