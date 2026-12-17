#!/usr/bin/env python3
"""Render every inline SVG diagram of a module to PNG, for visual review.

    python3 tools/render_diagrams.py 02-vpc            # all pages of one module
    python3 tools/render_diagrams.py 02-vpc concepts   # one page

Each <figure class="diagram"> is copied into a small harness page that links the
site's stylesheet, then screenshotted with headless Chrome at the width the site
shows it (760 px). Output: <temp folder>/courtside-diagrams/<module>/<page>-<n>.png
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
OUT = Path(tempfile.gettempdir()) / "courtside-diagrams"

HARNESS = """<!doctype html><html lang="en" data-theme="light"><head><meta charset="utf-8">
<link rel="stylesheet" href="file://{css}">
<style>body{{margin:0;padding:16px;width:760px}} figure{{margin:0}}</style></head>
<body>{figure}</body></html>"""


def render(module, only_page=None):
    folder = REPO / "site" / "modules" / module
    out = OUT / module
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for page in sorted(folder.glob("*.html")):
        if only_page and page.stem != only_page:
            continue
        text = page.read_text()
        figures = re.findall(r'<figure class="diagram[^"]*"[^>]*>.*?</figure>', text, re.S)
        for n, figure in enumerate(figures, 1):
            box = re.search(r'viewBox="\s*[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)"', figure)
            ratio = float(box.group(2)) / float(box.group(1)) if box else 0.6
            height = int(760 * ratio) + 150
            harness = out / f"{page.stem}-{n}.html"
            harness.write_text(HARNESS.format(css=REPO / "site" / "assets" / "styles.css", figure=figure))
            png = out / f"{page.stem}-{n}.png"
            subprocess.run(
                [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1.5",
                 f"--screenshot={png}", f"--window-size=800,{height}", f"file://{harness}"],
                capture_output=True, timeout=60,
            )
            harness.unlink()
            if png.exists():
                made.append(png)
    return made


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for path in render(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None):
        print(path)
