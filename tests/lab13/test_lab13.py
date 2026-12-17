"""Structure of the Lab 13 worksheet (site/modules/13-exam/lab.html), parsed with the standard library.

Lab 13 deploys nothing, so these tests are its whole offline check beyond tools/check_lab.py:
rounds and prompts, rating keys, scenarios, the AZ walk, the lab map's minutes, and every link.
"""
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

REPO = Path(__file__).resolve().parents[2]
SITE = REPO / "site"
PAGE = SITE / "modules" / "13-exam" / "lab.html"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "path"}


class Node:
    def __init__(self, tag, attrs, parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    def text(self):
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)

    def walk(self):
        for c in self.children:
            if isinstance(c, Node):
                yield c
                yield from c.walk()

    def find_all(self, tag=None, cls=None, **attrs):
        return [n for n in self.walk()
                if (tag is None or n.tag == tag) and (cls is None or cls in n.classes)
                and all(n.attrs.get(k.replace("_", "-")) == v for k, v in attrs.items())]


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def parse(path):
    b = TreeBuilder()
    b.feed(path.read_text(encoding="utf-8"))
    b.close()
    return b.root


@pytest.fixture(scope="module")
def doc():
    return parse(PAGE)


def sentences(text):
    return len(re.findall(r"[.!?](?:\s|$)", text.strip()))


def test_thirteen_rounds_one_per_lab(doc):
    rounds = doc.find_all("div", "l13-round")
    assert [r.attrs["data-round"] for r in rounds] == [f"r{n:02d}" for n in range(13)]
    slugs = [r.attrs["data-slug"] for r in rounds]
    assert [s[:2] for s in slugs] == [f"{n:02d}" for n in range(13)]
    for slug in slugs:
        for page in ("lab.html", "concepts.html", "decisions.html", "quiz.html"):
            assert (SITE / "modules" / slug / page).is_file(), f"{slug}/{page} (scorecard links to it)"


def test_every_round_has_three_prompts_each_with_a_reveal_and_a_rating(doc):
    for r in doc.find_all("div", "l13-round"):
        prompts = r.find_all("div", "l13-prompt")
        assert len(prompts) == 3, r.attrs["data-round"]
        for p in prompts:
            reveals = p.find_all("details", "reveal")
            assert len(reveals) == 1, r.attrs["data-round"]
            assert reveals[0].find_all("summary"), "reveal needs a summary (the keyboard-reachable control)"
            body = reveals[0].find_all("div", "reveal-body")[0].text()
            assert 2 <= sentences(body) <= 4, (r.attrs["data-round"], sentences(body), body[:80])
            question = [c for c in p.children if isinstance(c, Node) and c.tag == "p"]
            assert question and question[0].text().strip(), "prompt has no question"
            rates = p.find_all("div", "l13-rate")
            assert len(rates) == 1
            buttons = rates[0].find_all("button")
            assert [b.attrs.get("data-rate") for b in buttons] == ["got", "shaky", "missed"]
            assert all(b.attrs.get("type") == "button" and b.attrs.get("aria-pressed") == "false" for b in buttons)
            assert all(b.text().strip() for b in buttons), "rating buttons need visible text, not colour alone"
            assert rates[0].attrs.get("aria-label")


def test_rating_keys_are_unique_and_follow_the_store_convention(doc):
    keys = [g.attrs["data-key"] for g in doc.find_all("div", "l13-rate")]
    assert len(keys) == 39 and len(set(keys)) == 39
    assert all(re.fullmatch(r"r\d\d-[123]", k) for k in keys)
    script = PAGE.read_text(encoding="utf-8")
    assert '"rate:m13:lab:"' in script, "ratings must be stored as rate:<module>:<page>:<key>"
    assert '"done:' not in script, "the hub's progress keys (done:…) belong to app.js"


def test_ids_are_unique(doc):
    ids = [n.attrs["id"] for n in doc.walk() if "id" in n.attrs]
    dupes = {i for i in ids if ids.count(i) > 1}
    assert not dupes, dupes


def test_scenarios_have_one_correct_option_and_an_explanation_for_every_option(doc):
    cards = doc.find_all("div", "l13-scn")
    assert 6 <= len(cards) <= 8
    for card in cards:
        opts = card.find_all("button", "q-opt")
        assert len(opts) >= 3, card.attrs["id"]
        marks = [o.attrs.get("data-correct") for o in opts]
        assert set(marks) <= {"true", "false"}, card.attrs["id"]
        assert marks.count("true") == 1, card.attrs["id"]
        for o in opts:
            assert o.attrs.get("type") == "button"
            why = o.find_all("span", "why")
            assert len(why) == 1 and "hidden" in why[0].attrs, card.attrs["id"]
            assert len(why[0].text().strip()) > 40, (card.attrs["id"], why[0].text())
        letters = [o.find_all("span", "letter")[0].text() for o in opts]
        assert letters == list("ABCD"[:len(opts)])
        assert card.find_all("p", "l13-verdict"), "verdict line says the answer in words, not only colour"


def test_az_walk_answers(doc):
    rows = doc.find_all("div", "l13-az")
    assert len(rows) >= 10
    answers = [r.attrs.get("data-answer") for r in rows]
    assert set(answers) == {"keeps", "degrades", "stops"}, "use all three outcomes"
    for r in rows:
        picks = [b.attrs.get("data-pick") for b in r.find_all("button")]
        assert picks == ["keeps", "degrades", "stops"], r.attrs["id"]
        reason = r.find_all("div", "l13-az-a")[0].text().strip()
        assert sentences(reason) >= 2, r.attrs["id"]
    honest = {r.attrs["id"]: r.attrs["data-answer"] for r in rows}
    assert honest["az-aurora"] == "stops" and honest["az-nat"] == "stops" and honest["az-waste"] == "stops"


def minutes(text):
    m = re.search(r"(\d+)\s*min", text)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s*h(?:\s*(\d+))?", text)
    return int(m.group(1)) * 60 + int(m.group(2) or 0) if m else None


def test_lab_map_minutes_add_up_to_the_chip(doc):
    items = doc.find_all("ul", "lab-map")[0].find_all("li")
    parts = [minutes(li.find_all("span")[0].text()) for li in items]
    assert None not in parts and len(parts) == 7
    chip = [c.text() for c in doc.find_all("li", "chip") if re.search(r"About", c.text())][0]
    assert sum(parts) == minutes(chip), (parts, chip)
    assert 80 <= sum(parts) <= 100


def test_parts_and_lab_map_match(doc):
    h2 = [h.text() for h in doc.find_all("h2") if h.text().startswith("Part ")]
    titles = [li.find_all("b")[0].text() for li in doc.find_all("ul", "lab-map")[0].find_all("li")]
    assert h2 == titles
    assert h2[-1].endswith("Wrap up")


def _ids_of(path, cache={}):
    if path not in cache:
        cache[path] = {n.attrs["id"] for n in parse(path).walk() if "id" in n.attrs}
    return cache[path]


def test_every_internal_link_and_anchor_resolves(doc):
    hrefs = [a.attrs["href"] for a in doc.find_all("a") if a.attrs.get("href")]
    assert hrefs
    own = _ids_of(PAGE)
    for href in hrefs:
        parts = urlsplit(href)
        assert not parts.scheme and not parts.netloc, f"external link {href}"
        target = (PAGE.parent / parts.path).resolve() if parts.path else PAGE
        assert target.is_file(), href
        if parts.fragment:
            ids = own if target == PAGE else _ids_of(target)
            assert parts.fragment in ids, href


def test_scorecard_and_reset_exist(doc):
    assert doc.find_all("tbody", id="l13-score-body")
    reset = doc.find_all("button", id="l13-reset")
    assert reset and reset[0].attrs.get("type") == "button"
    assert "window.confirm" in PAGE.read_text(encoding="utf-8")


def test_nothing_on_the_page_deploys(doc):
    code = "\n".join(c.text() for c in doc.find_all("code"))
    assert "cdk deploy" not in code and "catchup" not in code
    for line in code.splitlines():
        if "courtside.py" in line:
            assert re.search(r"courtside\.py (ready( 13)?|open|status|off|teardown)\b", line), line


def _text(doc, tag, cls=None, **attrs):
    return " ".join(n.text() for n in doc.find_all(tag, cls, **attrs))


def test_corrected_facts_stay_corrected(doc):
    """Review (docs/review/lab13-check.md) corrected these; each was wrong in a way a learner would memorise."""
    aurora = doc.find_all("div", "l13-az", id="az-aurora")[0].text()
    assert "tries to create" not in aurora and "another AZ yourself" in aurora, \
        "single-instance Aurora in an AZ outage: AWS says create an instance in another AZ yourself"
    wrap = doc.find_all("li", "step", id="p7-s1")[0].text()
    assert "DynamoDB tables and CloudWatch alarms, for example, are outside" not in wrap, \
        "courtside.py status sweeps DynamoDB tables and alarms (_dynamodb, _alarms)"
    assert "Sweeping both Regions" in wrap, "status prints this line first"
    body = PAGE.read_text(encoding="utf-8")
    assert "Versioning and Object Lock already protect" not in body, "Object Lock is on the contracts bucket only"
    assert "cannot reserve at all" not in body, "reserving 0 is always possible"
    assert "measured an RPO" not in body and "drill measured" not in body, "the labs have not been run"


def test_status_claims_match_the_sweep(doc):
    """What the page says status sweeps must be a check courtside.py really runs."""
    src = (REPO / "tools" / "courtside.py").read_text(encoding="utf-8")
    for fn in ("_dynamodb", "_alarms", "_guardduty", "_kms", "_secrets", "_nat", "_load_balancers"):
        assert f", {fn})" in src, fn
    for absent in ("s3", "lambda", "logs", "ecr"):
        assert f'c("{absent}")' not in src, f"page says status does not sweep {absent}"
