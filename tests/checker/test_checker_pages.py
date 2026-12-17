"""End-to-end: the fixture pages through the page and cli checks.

The cli part runs the installed AWS CLI's parser in-process (no network); it is
skipped when `aws` is not on PATH.
"""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_lab as cl  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


FAKE_MANIFEST = {"stacks": [{"id": "Lab01-PlaybookVault", "region": "us-west-2", "kind": "platform"}],
                 "faults": [], "retires": []}


@pytest.fixture(autouse=True)
def no_run_labs(monkeypatch):
    """The fixtures play labs 01 and 13 as never run; which labs really ran must not change these tests."""
    monkeypatch.setattr(cl, "RUN_LABS", set())


def lab_for(page):
    """Lab 01 with a fixed manifest, so the tests do not depend on what infra/ holds today."""
    lab = cl.Lab("01", FIXTURES / page)
    lab.manifest = FAKE_MANIFEST
    lab.full_manifest = {"lab01": FAKE_MANIFEST}
    return lab


def test_good_page_passes_page_check():
    r = cl.check_page(lab_for("good_lab.html")).finish()
    assert r.status == "PASS", [i.message for i in r.failures]


def test_bad_page_page_check_finds_each_mistake():
    r = cl.check_page(lab_for("bad_lab.html")).finish()
    text = "\n".join(f"{i.where} {i.text} {i.message}" for i in r.failures)
    for expected in ("hex colour", "external resource", "duplicate step id", "#nowhere",
                     "no wrap-up part", "ready 01", "node --check"):
        assert expected in text, expected


def test_plan_sketch_is_reported():
    lab = cl.Lab("02", FIXTURES / "plan_lab.html")
    r = cl.check_page(lab).finish()
    assert any("Plan only" in i.message for i in r.failures)


def _without_callout(tmp_path, nn):
    """The good fixture as lab nn's page, with the verification callout removed."""
    text = (FIXTURES / "good_lab.html").read_text()
    start = text.index('<div class="callout trap"><span class="label">Not yet run end to end')
    text = text[:start] + text[text.index("</div>", start) + len("</div>"):]
    text = text.replace('data-module="m01"', f'data-module="m{nn}"').replace("ready 01", f"ready {nn}")
    page = tmp_path / "lab.html"
    page.write_text(text)
    lab = cl.Lab(nn, page)
    lab.manifest = FAKE_MANIFEST
    lab.full_manifest = {f"lab{nn}": FAKE_MANIFEST}
    return lab


def test_no_stack_lab_needs_no_verification_callout(tmp_path):
    """Lab 13 has no stack, tool or aws command, so the callout's claims would be false on its page."""
    r = cl.check_page(_without_callout(tmp_path, "13")).finish()
    assert not any("verification callout" in i.message for i in r.failures), [i.message for i in r.failures]


def test_lab_with_stacks_still_needs_verification_callout(tmp_path):
    r = cl.check_page(_without_callout(tmp_path, "01")).finish()
    assert any("verification callout" in i.message for i in r.failures)


def test_line_numbers_point_at_the_command():
    lab = lab_for("bad_lab.html")
    lines = (FIXTURES / "bad_lab.html").read_text().splitlines()
    for cmd, block in lab.commands:
        n = int(lab.where(block, cmd).rsplit(":", 1)[1])
        assert cmd.argv[0] in lines[n - 1] or cmd.argv[0] in ("cd", "npx"), (n, cmd.text)


# The parser check runs the AWS CLI's own Python. A Homebrew install exposes it; the bundled installer (CI runners) does not.
@pytest.mark.skipif(cl.aws_cli_python()[0] is None, reason="AWS CLI v2 with its own Python (e.g. Homebrew) not found")
def test_cli_check_on_fixtures():
    good = cl.check_cli(lab_for("good_lab.html")).finish()
    assert good.status == "PASS", [(i.text, i.message) for i in good.failures]
    bad = cl.check_cli(lab_for("bad_lab.html")).finish()
    text = "\n".join(f"{i.text} :: {i.message}" for i in bad.failures)
    assert "Unknown options: --vpc-idz" in text
    assert "invalid choice 'describe-vpcz'" in text
    assert "bare `aws` command" in text
    assert "Vpcs[0.VpcId" in text
    assert "no field 'VpcID'" in text
    assert "Tags[0].Key" in text                     # malformed shorthand
    assert "--role-session-name" in text             # missing required option
    assert len(bad.failures) == 7


def test_references_session_and_platform_rules():
    r = cl.check_references(lab_for("bad_lab.html"), None).finish()
    text = "\n".join(i.message for i in r.failures)
    assert "Session-Forgotten is deployed here but never destroyed" in text
    assert "platform stack Lab01-PlaybookVault is destroyed" in text
    good = cl.check_references(lab_for("good_lab.html"), None).finish()
    # Session-Demo is closed by `courtside.py off`; tools/lab01.py may or may not exist yet, so ignore it
    rest = [i.message for i in good.failures if "lab01.py" not in i.message and "lab01.py" not in i.text]
    assert rest == []
    assert any("Session-Demo" in i.text for i in good.warnings)
