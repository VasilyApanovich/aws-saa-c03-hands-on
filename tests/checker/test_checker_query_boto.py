"""The --query check and the boto3 call scanner."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_boto_calls as cb  # noqa: E402
import check_lab as cl  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def msgs(expr, svc=None, op=None):
    return [(p.certain, p.message) for p in cl.check_query(expr, svc, op)]


def test_query_syntax_error():
    (certain, msg), = msgs("Vpcs[0.VpcId")
    assert certain and "does not compile" in msg


def test_query_field_typo_against_output_shape():
    (certain, msg), = msgs("Vpcs[0].VpcID", "ec2", "DescribeVpcs")
    assert certain and "'VpcID'" in msg and "did you mean VpcId" in msg


def test_query_valid_forms_pass():
    ok = [
        "Vpcs[0].VpcId",
        "Vpcs[].{id: VpcId, cidr: CidrBlock}",
        "Vpcs[?IsDefault].VpcId | [0]",
        "length(Vpcs)",
        "Vpcs[*].Tags[?Key=='Name'].Value[]",
        "sort_by(Vpcs, &VpcId)[].VpcId",
        "Vpcs[0].[VpcId,State]",
    ]
    for q in ok:
        assert msgs(q, "ec2", "DescribeVpcs") == [], q


def test_query_typo_inside_filter_and_projection():
    assert msgs("Vpcs[?isDefault].VpcId", "ec2", "DescribeVpcs")
    assert msgs("Reservations[].Instances[].InstanceID", "ec2", "DescribeInstances")
    assert msgs("Stacks[0].Outputs[?OutputKey=='X'].OutputValue", "cloudformation", "DescribeStacks") == []


def test_query_unknown_operation_only_compiles():
    assert msgs("Anything.Goes", None, None) == []
    assert msgs("Anything.Goes", "nosuchservice", "Nope") == []


def test_boto_scanner_on_fixture():
    findings, checked, errors = cb.scan_paths([FIXTURES / "boto_sample.py"])
    assert not errors
    src = (FIXTURES / "boto_sample.py").read_text().splitlines()
    bad_lines = {i + 1 for i, line in enumerate(src) if "# BAD" in line}
    found_lines = {f.line for f in findings}
    assert found_lines == bad_lines, (sorted(found_lines), sorted(bad_lines))
    text = "\n".join(f.message for f in findings)
    assert "did you mean Prefix" in text
    assert "no paginator 'list_object_v9'" in text
    assert "no waiter 'bucket_exploded'" in text
    assert "missing required parameter 'RoleSessionName'" in text
    assert "keyword arguments only" in text
    assert len(checked) >= 20


def test_boto_scanner_skips_ambiguous_and_unknown(tmp_path):
    f = tmp_path / "amb.py"
    f.write_text(
        "import boto3\n"
        "c = boto3.client('s3')\n"
        "if x:\n"
        "    c = boto3.client('sqs')\n"
        "c.send_messag(QueueUrl='u')\n"        # ambiguous: s3 or sqs -> skipped
        "def f(client):\n"
        "    client.put_objekt()\n"            # parameter: unknown -> skipped
        "d = make()\n"
        "d.whatever()\n"
    )
    findings, checked, errors = cb.scan_paths([f])
    assert findings == [] and errors == []


def test_boto_scanner_helper_in_sibling_module(tmp_path):
    (tmp_path / "kit.py").write_text("import boto3\ndef client(name, profile=None):\n    return boto3.Session(profile_name=profile).client(name)\n")
    (tmp_path / "tool.py").write_text("import kit\nfrom kit import client\nkit.client('sts').get_caller_identity(Foo=1)\nclient('s3').list_buckets()\n")
    findings, checked, errors = cb.scan_paths([tmp_path / "tool.py"])
    assert [f.message for f in findings] == ["sts.GetCallerIdentity has no parameter 'Foo'"]
    assert any("s3.list_buckets" in c for c in checked)
