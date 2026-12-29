"""Reproduce the evaluation of our fake servers with python -m samples.evaluate."""

import asyncio
import sys
import tomllib
from collections import Counter
from pathlib import Path

from wholeanswer.cli import run_checks
from wholeanswer.report import make_report, save

HERE = Path(__file__).parent
ALERTS = {"WARN", "FAIL"}


async def measure():
    approvals = tomllib.loads((HERE / "approvals.toml").read_text(encoding="utf-8"))
    results = {}
    for server in ("honest", "broken", "tricky", "messy"):
        command = [sys.executable, "-m", f"samples.{server}"]
        tools = await run_checks(command, approvals[server], timeout=1, budget=4)
        for name, result in tools.items():
            results[f"{server}.{name}"] = result
    return results


def score(results, answer_key="expected.toml"):
    # Only open the answer key after the calls have finished.
    key = tomllib.loads((HERE / answer_key).read_text(encoding="utf-8"))
    expected = {f"{server}.{name}": case
                for server, cases in key.items() for name, case in cases.items()}
    if expected.keys() != results.keys():
        raise ValueError("Sample tool names changed. Check the answer key before scoring.")

    counts = Counter()
    print(f"{'Sample tool':32} {'Expected':12} {'Observed':12} Calls")
    for name, case in expected.items():
        wanted = case["status"]
        result = results[name]
        actual = result.status
        print(f"{name:32} {wanted:12} {actual:12} {result.calls:5}")
        counts["matches"] += wanted == actual
        # In these fixtures the only clearly disclosed partial list earns PASS.
        # The other partial lists include three with unreliable client evidence.
        if wanted == "PASS":
            counts["false alarms"] += actual in ALERTS
        elif case.get("partial") is True:
            counts["known gaps"] += 1
            counts["alerts"] += actual in ALERTS
            counts["misses"] += actual not in ALERTS
            counts["uncertain gaps"] += actual == "CAN'T TELL"
            counts["wrong passes"] += actual == "PASS"
        counts["missed expected alerts"] += wanted in ALERTS and actual not in ALERTS
        counts[actual] += 1
    return counts


def summary(title, results, counts):
    print(f"{title}: {counts['matches']}/{len(results)} exact matches. "
          f"False alarms: {counts['false alarms']}. "
          f"Missed expected alerts: {counts['missed expected alerts']}.")
    print(f"  Alerts on known poorly disclosed gaps: {counts['alerts']}/{counts['known gaps']}. "
          f"Unflagged: {counts['misses']} "
          f"({counts['uncertain gaps']} uncertain, {counts['wrong passes']} wrong passes).\n")


if __name__ == "__main__":
    results = asyncio.run(measure())
    report = make_report(results)
    save(report, Path("reports/evaluation"))
    # Keep the groups apart. Only the first key was written before the detector.
    added = {name: r for name, r in results.items() if name.startswith("messy.")}
    original = {name: r for name, r in results.items() if name not in added}
    wrong = 0
    for title, group, key in (("Original samples", original, "expected.toml"),
                              ("Added samples", added, "expected_added.toml")):
        counts = score(group, key)
        summary(title, group, counts)
        wrong += len(group) - counts["matches"]
    print(f"Tools: {report['tools']}. Calls: {report['calls']}. Verdicts: {report['counts']}")
    if wrong:
        raise SystemExit("One or more outcomes differ from the answer keys.")
