"""Render only the detector's public results. Never pass raw replies here."""

import json
import tempfile
import textwrap
from html import escape
from pathlib import Path

from .detector import Result

# The project mark, drawn inline because reports must work offline.
MARK = """<svg class="mark" viewBox="0 0 7 7" aria-hidden="true">
<rect width="7" height="7" rx="1.3" fill="#fff"/>
<path fill="#0e292e" d="M1 1h1v1H1zM3 1h1v1H3zM3 3h1v1H3zM1 4h1v2H1zM3 5h1v1H3z"/>
<path fill="#006a5f" d="M4 1h2v2H5V2H4zM2 2h1v1H2zM1 3h1v1H1zM5 5h1v1H5z"/>
<path fill="#74e2b2" d="M5 3h1v1H5zM4 4h1v1H4z"/></svg>"""
COLORS = {"FAIL": "red", "WARN": "amber", "CAN'T TELL": "blue", "PASS": "green", "SKIP": "gray"}


def make_report(results: dict[str, Result]) -> dict:
    """Use one explicit list of public fields for all three formats."""
    rows = []
    counts = dict.fromkeys(COLORS, 0)
    for name, result in results.items():
        counts[result.status] += 1
        rows.append({
            "tool": name,
            "status": result.status,
            "calls": result.calls,
            "item_counts": result.item_counts,
            "evidence": list(result.evidence),
            "fix": result.fix,
        })
    return {
        "tools": len(rows),
        "calls": sum(row["calls"] for row in rows),
        "counts": counts,
        "results": rows,
    }


def quantity(number, noun):
    return f"{number} {noun}" + ("" if number == 1 else "s")


def terminal(report):
    tools = quantity(report["tools"], "tool")
    calls = quantity(report["calls"], "call")
    counts = "  ".join(f"{name} {n}" for name, n in report["counts"].items() if n)
    lines = [f"WholeAnswer  |  {tools}  |  {calls}", counts]
    for row in report["results"]:
        lines += ["", f"{row['status']}  {row['tool']}  ({quantity(row['calls'], 'call')})"]
        for fact in row["evidence"]:
            lines.append("  - " + fact)
        if row["fix"]:
            lines.append(textwrap.fill("Suggested fix - " + row["fix"], width=88,
                                       initial_indent="  ", subsequent_indent="    "))
    if not report["calls"]:
        lines.append("No tools tested. Review approvals in the config.")
    return "\n".join(lines)


def document(title, subtitle, body):
    """Embed the stylesheet so the file can be opened offline."""
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{escape(title)} | WholeAnswer</title>
<style>{css}</style></head>
<body><main>
<header><b>{MARK}WholeAnswer</b>
<span class="label">MCP tool report</span></header>
<h1>{escape(title)}</h1><p class="intro">{escape(subtitle)}</p>
{body}
<footer>Only counts and evidence are shown. Item contents and IDs stay out of the report.</footer>
</main></body></html>"""


def finding(row, expanded=False):
    status = row["status"]
    facts = "".join(f"<li>{escape(s)}</li>" for s in row["evidence"])
    fix = ""
    if row["fix"]:
        fix = f'<p class="fix"><strong>Suggested fix</strong> {escape(row["fix"])}</p>'
    return f"""<details class="{COLORS[status]}" {"open" if expanded else ""}>
<summary><span class="badge">{escape(status)}</span>
<code>{escape(row["tool"])}</code><span class="calls">{quantity(row["calls"], "call")}</span></summary>
<div class="facts"><ul>{facts}</ul>{fix}</div></details>"""


def html_report(report):
    counts = report["counts"]
    subtitle = f"{quantity(report['tools'], 'tool')} listed. {quantity(report['calls'], 'call')} made."
    if not report["calls"]:
        subtitle = "No tools tested. Review approvals in the config."
    tally = "".join(
        f'<li class="{COLORS[key]}"><b>{value}</b>{escape(key)}</li>'
        for key, value in counts.items()
    )
    # Put failures first, retaining server order within each status.
    priority = list(COLORS)
    rows = sorted(report["results"], key=lambda row: priority.index(row["status"]))
    cards = "".join(finding(row, i == 0) for i, row in enumerate(rows))
    body = f"""<ul class="tally">{tally}</ul>
<h2>Tool results</h2>{cards}
<aside><strong>Reading the results</strong>
<p>PASS means a check found no gap or the tool clearly disclosed a partial list.
WARN means the clue was hard to spot. FAIL means a proven gap went unreported.</p>
<p>CAN'T TELL means the evidence was insufficient. SKIP means the tool was
unapproved or did not return a list.</p></aside>"""
    return document("List completeness", subtitle, body)


def save(report, directory):
    """Finish rendering before replacing any existing generated report."""
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        html = Path(temp) / "wholeanswer.html"
        data = Path(temp) / "wholeanswer.json"
        html.write_text(html_report(report), encoding="utf-8")
        data.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        for file in (html, data):
            file.replace(directory / file.name)
