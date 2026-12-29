"""Copy the two reviewed sample reports into docs/ with links back to the site.

Run python -m samples.demo and python -m samples.evaluate first, then
python -m samples.site from the project root.
"""

from pathlib import Path

PAGES = {"reports/demo/demo.html": "demo.html", "reports/evaluation/wholeanswer.html": "sample.html"}
LABEL = '<span class="label">MCP tool report</span>'
HOME = '<a class="label" href="index.html">← Back to WholeAnswer</a>'


def build(root):
    for source, name in PAGES.items():
        page = (root / source).read_text(encoding="utf-8")
        if page.count(LABEL) != 1:
            raise SystemExit("Report layout changed. Update samples/site.py.")
        # Local reports have no home page, so only the site copies get this link.
        (root / "docs" / name).write_text(page.replace(LABEL, HOME), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build(Path("."))
    print("Updated docs/demo.html and docs/sample.html.")
