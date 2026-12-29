"""Run from the project root with python -m samples.demo."""

import json
import sys
import tempfile
from pathlib import Path

from wholeanswer.cli import main
from wholeanswer.config import identity
from wholeanswer.report import document, finding

# These expectations describe our own two fixtures, never an external server.
CASES = [("broken", "FAIL", 1), ("fixed", "PASS", 0)]


def run_demo(directory):
    rows = []
    for mode, expected, code in CASES:
        print(f"\n{mode.upper()} SAMPLE   |   Expected {expected}", flush=True)
        target = [sys.executable, "-m", "samples.demo_server", mode]
        output = directory / mode
        # Approve only this local fake tool. Both runs use identical settings.
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp) / "demo.toml"
            config.write_text(f'''server_id = "{identity(target)}"
[tools.list_records]
approved = true
limit_arg = "limit"
''', encoding="utf-8")
            exit_code = main(["test", str(config), "--report-dir", str(output), "--", *target])
        print(f"Exit code {exit_code}")
        if exit_code != code:
            raise SystemExit("Unexpected exit code. Demo stopped.")
        report = json.loads((output / "wholeanswer.json").read_text(encoding="utf-8"))
        row, = report["results"]
        if row["tool"] != "list_records" or row["status"] != expected:
            raise SystemExit("Unexpected tool verdict. Demo stopped.")
        rows.append(row)
        if mode == "broken":
            print("\nFIX   |   Keep the same page. Add total, truncated and a visible warning.")

    normal = rows[0]["item_counts"]["normal"]
    total = rows[1]["item_counts"]["reported_total"]
    for row in rows:
        counts = row["item_counts"]
        if counts["normal"] != normal or counts["higher_limit"] != total:
            raise SystemExit("The sample counts changed between runs.")
    page = document(
        "One list, two replies",
        "We ran the same check twice on our own sample MCP server with fake records.",
        f"""<div class="change">
        <div class="scale"><strong>{normal} shown</strong><span>{total - normal} more records</span></div>
        <div class="bar"><div style="width:{normal / total:.2%}"></div></div>
        Both versions return the same first page. The fix adds a total, a
        <code>truncated</code> flag and a warning that only {normal} of {total} records are shown.</div>
        <div class="pair">
        <section><h2>Before the fix</h2>{finding(rows[0], True)}</section>
        <section><h2>After the fix</h2>{finding(rows[1], True)}</section>
        </div>""",
    )
    (directory / "demo.html").write_text(page, encoding="utf-8")
    print("\nDemo verified. The silent list failed and the disclosed list passed.")


if __name__ == "__main__":
    run_demo(Path("reports/demo"))
    print("Open reports/demo/demo.html to compare both runs.")
