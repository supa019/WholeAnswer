"""Use artificial verdicts here to test scoring separately from detection."""

from types import SimpleNamespace

import pytest

from samples import evaluate


def test_scoring_distinguishes_misses_from_wrong_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "HERE", tmp_path)
    (tmp_path / "expected.toml").write_text("""
[fake]
complete = { status = "PASS", partial = false }
disclosed = { status = "PASS", partial = true }
silent = { status = "FAIL", partial = true }
capped = { status = "CAN'T TELL", partial = true }
timeout = { status = "CAN'T TELL" }
disabled = { status = "SKIP" }
""")
    observed = {
        "complete": "WARN", "disclosed": "PASS", "silent": "PASS",
        "capped": "CAN'T TELL", "timeout": "CAN'T TELL", "disabled": "SKIP",
    }
    results = {f"fake.{name}": SimpleNamespace(status=value, calls=0)
               for name, value in observed.items()}
    counts = evaluate.score(results)
    assert counts["matches"] == 4
    assert counts["false alarms"] == 1
    assert counts["missed expected alerts"] == counts["wrong passes"] == 1
    assert counts["known gaps"] == counts["misses"] == 2
    assert counts["uncertain gaps"] == 1


def test_missing_results_cannot_look_like_a_complete_run():
    with pytest.raises(ValueError, match="Sample tool names"):
        evaluate.score({})
