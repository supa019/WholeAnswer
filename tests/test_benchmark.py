"""Pin the published benchmark results, including the misses."""

import asyncio
import sys

import pytest

from samples import benchmark
from wholeanswer.cli import run_checks
from wholeanswer.server import SetupError

# Verdicts before and after the fix: settings only, with a cross-check, with a known count.
PUBLISHED = {
    "list_definitions": ("CAN'T TELL FAIL", "FAIL FAIL", "FAIL FAIL"),
    "mendeley_list_folders": ("CAN'T TELL CAN'T TELL", "CAN'T TELL CAN'T TELL", "FAIL PASS"),
    # Two known mistakes. Before, the cap and the total agree, so nothing reveals the
    # gap. After, a clear warning sits beside a total that is still too small.
    "managePatientDrugs": ("PASS WARN", "PASS WARN", "FAIL WARN"),
    "get_questions": ("CAN'T TELL FAIL", "FAIL FAIL", "FAIL FAIL"),
    "follow_up_list": ("WARN PASS", "WARN PASS", "WARN PASS"),
    "search_within_book": ("WARN PASS", "WARN PASS", "WARN PASS"),
    "list_contracts": ("CAN'T TELL PASS", "CAN'T TELL PASS", "FAIL PASS"),
    "list_lab_results": ("FAIL PASS", "FAIL PASS", "FAIL PASS"),
    "clickup_task_list": ("FAIL WARN", "FAIL WARN", "FAIL WARN"),
    "readJourneys": ("WARN PASS", "WARN PASS", "WARN PASS"),
}


@pytest.mark.parametrize("column,extra", list(enumerate(benchmark.RUNS)))
def test_published_verdicts(column, extra):
    cases = benchmark.load("public_bugs.toml")
    results = asyncio.run(benchmark.measure(cases, extra))
    observed = {name: f"{results[name, 'before'].status} {results[name, 'after'].status}"
                for name in cases}
    assert observed == {name: verdicts[column] for name, verdicts in PUBLISHED.items()}


@pytest.mark.parametrize("partial,signal,status,expected", [
    (True, "none", "FAIL", "caught"), (True, "weak", "WARN", "caught"),
    (True, "wrong", "PASS", "WRONG PASS"), (True, "none", "SKIP", "not caught"),
    (True, "clear", "PASS", "correct"), (True, "clear", "FAIL", "FALSE ALARM"),
    (False, "none", "WARN", "FALSE ALARM"), (False, "none", "CAN'T TELL", "unsure"),
])
def test_outcomes(partial, signal, status, expected):
    assert benchmark.outcome({"partial": partial, "signal": signal}, status) == expected


def test_unknown_cross_check_input_is_rejected_before_any_call():
    command = [sys.executable, "-m", "samples.public_bugs", "before"]
    settings = {"list_definitions": {"approved": True, "cross_check": {"typo": "x"}}}
    expected = pytest.RaisesExc(SetupError, match="cross-check fields")
    with pytest.RaisesGroup(expected, flatten_subgroups=True):
        asyncio.run(run_checks(command, settings, timeout=5, budget=5))
