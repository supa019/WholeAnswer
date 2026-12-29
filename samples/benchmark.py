"""Test WholeAnswer on local copies of ten public bugs. Run python -m samples.benchmark."""

import asyncio
import sys
import tomllib
from collections import Counter
from pathlib import Path

from wholeanswer.cli import run_checks

HERE = Path(__file__).parent
RUNS = {None: "Settings only", "cross-check": "With a cross-check",
        "count": "With the true count"}


def load(name):
    return tomllib.loads((HERE / name).read_text(encoding="utf-8"))


async def measure(cases, extra=None):
    """Return one result per tool and version. Extra is None, "cross-check" or "count"."""
    async def one_server(version):
        settings = {}
        for name, case in cases.items():
            options = dict(case[version])
            records = options.pop("records")
            cross_check = options.pop("cross_check", None)
            settings[name] = {"approved": True, **options}
            if extra == "cross-check" and cross_check:
                settings[name]["cross_check"] = cross_check
            if extra == "count":
                settings[name]["expected_count"] = records
        command = [sys.executable, "-m", "samples.public_bugs", version]
        tools = await run_checks(command, settings, timeout=5, budget=5)
        return {(name, version): result for name, result in tools.items()}

    first, second = await asyncio.gather(one_server("before"), one_server("after"))
    return first | second


def outcome(truth, status):
    """Compare a verdict with the true state of the list."""
    alert = status in ("WARN", "FAIL")
    if truth["partial"] and truth["signal"] != "clear":
        return "caught" if alert else "WRONG PASS" if status == "PASS" else "not caught"
    return "FALSE ALARM" if alert else "correct" if status == "PASS" else "unsure"


def score(results, truth):
    return {key: outcome(truth[key[0]][key[1]], result.status)
            for key, result in results.items()}


def show(title, cases, results, outcomes):
    print(f"\n{title}\n{'Project':16} {'Before':12} {'':12} {'After':12}")
    for name, case in cases.items():
        cells = [f"{part:12}" for version in ("before", "after")
                 for part in (results[name, version].status, outcomes[name, version])]
        print(f"{case['project']:16}", *cells)
    for version in ("before", "after"):
        counts = Counter(value for key, value in outcomes.items() if key[1] == version)
        print(f"{version.title()}: " + ", ".join(f"{n} {value}" for value, n in counts.items()))


if __name__ == "__main__":
    cases = load("public_bugs.toml")
    runs = [asyncio.run(measure(cases, extra)) for extra in RUNS]
    # Only open the truth after the calls have finished.
    truth = load("expected_public.toml")
    for title, results in zip(RUNS.values(), runs):
        show(title, cases, results, score(results, truth))
