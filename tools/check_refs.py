#!/usr/bin/env python3
"""Check that every reference URL in a module's quiz bank still resolves.

    python3 tools/check_refs.py 02-vpc

Prints one line per problem: a non-200 status, or a redirect to a different page
(AWS docs redirect removed pages to a landing page, which still returns 200).
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def urls_for(module):
    bank = REPO / "site" / "modules" / module / "quiz-data.js"
    js = ("global.window={};require(%s);const out=[];for(const b of Object.values(window.SAA_QUIZ))"
          "for(const q of b.questions)for(const r of (q.refs||[]))out.push([q.id,r.url]);console.log(JSON.stringify(out));"
          % json.dumps(str(bank)))
    return json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)


def probe(item):
    qid, url = item
    done = subprocess.run(["curl", "-s", "-L", "-o", "/dev/null", "--max-time", "20", "-w", "%{http_code} %{url_effective}", url],
                          capture_output=True, text=True)
    code, _, final = done.stdout.partition(" ")
    same = final.split("#")[0].rstrip("/") == url.split("#")[0].rstrip("/")
    if code != "200":
        return f"{qid}  HTTP {code or 'no answer'}  {url}"
    if not same:
        return f"{qid}  redirected  {url}  ->  {final}"
    return None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    items = urls_for(sys.argv[1])
    with ThreadPoolExecutor(8) as pool:
        problems = [p for p in pool.map(probe, items) if p]
    print(f"{len(items)} reference links checked, {len(problems)} problem(s)")
    for line in problems:
        print(" ", line)
