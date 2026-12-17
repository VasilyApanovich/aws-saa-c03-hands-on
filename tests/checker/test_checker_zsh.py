"""zsh is not bash: comments, unsplit variables, unquoted --query globs."""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_lab as cl  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def zsh_result():
    return cl.check_zsh(cl.Lab("01", FIXTURES / "zsh_lab.html")).finish()


def test_find_comments():
    text = ("# whole line\n  # indented\naws s3 ls  # trailing\necho '#' \"#\" a#b $# ${#x}\n"
            "cat <<EOF\n# body\nEOF\necho x;# after semicolon\n")
    got = [(k, kind) for k, _, kind in cl.find_comments(text)]
    assert got == [(0, "line"), (1, "line"), (2, "trailing"), (7, "trailing")]


def test_comments_in_pasted_blocks_fail_and_nocopy_is_fine():
    r = zsh_result()
    lines = (FIXTURES / "zsh_lab.html").read_text().splitlines()
    comment_fails = [i for i in r.failures if "comment" in i.message]
    assert len(comment_fails) == 2
    for i in comment_fails:
        n = int(i.where.rsplit(":", 1)[1])
        assert "BAD-COMMENT" in lines[n - 1]


def test_query_yields_list():
    assert cl.query_yields_list("Reservations[].Instances[].InstanceId") is True
    assert cl.query_yields_list("Vpcs[?IsDefault].VpcId") is True
    assert cl.query_yields_list("Roots[0].[Id,Name]") is True
    assert cl.query_yields_list("Vpcs[0].VpcId") is None                     # a field: needs the shape
    assert cl.query_yields_list("Vpcs[0].VpcId", "ec2", "DescribeVpcs") is False
    assert cl.query_yields_list("length(Vpcs)") is False
    assert cl.query_yields_list("taskArns", "ecs", "ListTasks") is True      # from the output shape
    assert cl.query_yields_list("nextToken", "ecs", "ListTasks") is False
    assert cl.query_yields_list("Whatever") is None


def test_option_is_list():
    assert cl.option_is_list("ec2", "terminate-instances", "--instance-ids") is True
    assert cl.option_is_list("ecs", "describe-tasks", "--tasks") is True
    assert cl.option_is_list("ecs", "stop-task", "--task") is False
    assert cl.option_is_list("s3api", "list-objects-v2", "--bucket") is False
    assert cl.option_is_list("ec2", "no-such-op", "--x") is None


def test_unsplit_variables():
    r = zsh_result()
    fails = [i.text for i in r.failures if "ONE argument" in i.message]
    warns = [i.text for i in r.warnings]
    assert any(t.startswith('--instance-ids "$IDS"') for t in fails)
    assert any(t.startswith("--tasks $STOPPED") for t in fails)
    assert len(fails) == 2, fails
    assert any(t.startswith("--subnet-ids $SUBNETS") for t in warns), warns     # name says list, source unknown
    assert not any("$VPC" in t or "ids[@]" in t or "${=IDS}" in t for t in fails + warns)


@pytest.mark.skipif(shutil.which("aws") is None, reason="AWS CLI not installed")
def test_unquoted_query_glob_message():
    r = cl.check_cli(cl.Lab("01", FIXTURES / "zsh_lab.html")).finish()
    msgs = [i.message for i in r.failures if i.text == "Vpcs[0].VpcId"]
    assert msgs and "unquoted --query" in msgs[0] and "single quotes" in msgs[0]
