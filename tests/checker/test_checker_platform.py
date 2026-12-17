"""The platform checks: contract tables, billing guard, session pairing, parameters, routes."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_lab as cl  # noqa: E402


# ---------------------------------------------------------------- contract tables

def test_contract_param_table():
    t = cl.contract_params()
    assert t["api/id"] == ("lab00", "Courtside-Scores")
    assert t["site/v0-url"] == ("lab00", "Courtside-SiteV0")
    assert t["network/private-route-table-b"] == ("lab02", "Courtside-Network")
    assert t["lake/workgroup"] == ("lab11", "Courtside-Lake")


def test_contract_route_table():
    rows = cl.contract_routes()
    assert ("lab00", "PUT", "/api/scores/{game_id}", True, "scoreboard") in rows
    assert ("lab00", "GET", "/api/scores", False, "scoreboard") in rows
    assert ("lab07", "GET", "/api/teams/{team}", False, "standings") in rows
    assert all(path.startswith("/api/") for _, _, path, _, _ in rows)


# ---------------------------------------------------------------- billing guard

def tpl(**resources):
    return {"Resources": {k: {"Type": t, "Properties": p} for k, (t, p) in resources.items()}}


def test_billing_flags_idle_cost():
    t = tpl(
        Nat=("AWS::EC2::NatGateway", {}),
        Ip=("AWS::EC2::EIP", {}),
        Alb=("AWS::ElasticLoadBalancingV2::LoadBalancer", {}),
        Asg=("AWS::AutoScaling::AutoScalingGroup", {"MinSize": "1", "MaxSize": "2"}),
        Db=("AWS::RDS::DBInstance", {"DBInstanceClass": "db.t4g.micro"}),
        Aurora=("AWS::RDS::DBCluster", {"ServerlessV2ScalingConfiguration": {"MinCapacity": 0.5, "MaxCapacity": 2}}),
        Vpce=("AWS::EC2::VPCEndpoint", {"VpcEndpointType": "Interface"}),
        Waf=("AWS::WAFv2::WebACL", {}),
        Zone=("AWS::Route53::HostedZone", {}),
        Kin=("AWS::Kinesis::Stream", {"ShardCount": 1}),
        Tbl=("AWS::DynamoDB::Table", {}),
        Cache=("AWS::ElastiCache::ServerlessCache", {}),
    )
    fails = {lid for lid, _, level, _ in cl.billing_problems(t) if level == "fail"}
    assert fails == {"Nat", "Ip", "Alb", "Asg", "Db", "Aurora", "Vpce", "Waf", "Zone", "Kin", "Tbl", "Cache"}


def test_billing_accepts_what_costs_nothing_idle():
    t = tpl(
        Asg=("AWS::AutoScaling::AutoScalingGroup", {"MinSize": "0", "MaxSize": "2"}),
        Db=("AWS::RDS::DBInstance", {"DBInstanceClass": "db.serverless"}),
        Aurora=("AWS::RDS::DBCluster", {"ServerlessV2ScalingConfiguration": {"MinCapacity": 0, "MaxCapacity": 2}}),
        S3e=("AWS::EC2::VPCEndpoint", {"ServiceName": "com.amazonaws.us-west-2.s3"}),
        Tbl=("AWS::DynamoDB::Table", {"BillingMode": "PAY_PER_REQUEST"}),
        Kin=("AWS::Kinesis::Stream", {"StreamModeDetails": {"StreamMode": "ON_DEMAND"}}),
        Fn=("AWS::Lambda::Function", {}),
        Api=("AWS::ApiGatewayV2::Api", {}),
    )
    assert cl.billing_problems(t) == []


def test_billing_warnings_for_small_monthly_fees():
    res = {"Key": ("AWS::KMS::Key", {}), "Sec": ("AWS::SecretsManager::Secret", {})}
    res.update({f"A{i}": ("AWS::CloudWatch::Alarm", {}) for i in range(11)})
    res.update({f"D{i}": ("AWS::CloudWatch::Dashboard", {}) for i in range(4)})
    probs = cl.billing_problems(tpl(**res))
    assert {lvl for _, _, lvl, _ in probs} == {"warn"}
    assert len(probs) == 4


# ---------------------------------------------------------------- session pairing

def ev(line, verb, name):
    return (line, verb, name, f"page:{line}", f"cdk {verb} {name}")


def test_session_stack_must_be_destroyed_later():
    kinds = {"Session-Nat": "session", "Courtside-Network": "platform"}
    assert cl.session_pairing([ev(10, "deploy", "Session-Nat"), ev(90, "destroy", "Session-Nat")], [], kinds, set(), True) == []
    assert cl.session_pairing([ev(10, "deploy", "Session-Nat")], [95], kinds, set(), True) == []
    (p,) = cl.session_pairing([ev(10, "deploy", "Session-Nat")], [], kinds, set(), True)
    assert "never destroyed" in p[2]
    (p,) = cl.session_pairing([ev(90, "destroy", "Session-Nat"), ev(100, "deploy", "Session-Nat")], [5], kinds, set(), True)
    assert p[0] == "page:100"


def test_platform_stack_destroyed_only_when_retired():
    kinds = {"Courtside-SiteV0": "platform"}
    (p,) = cl.session_pairing([ev(50, "destroy", "Courtside-SiteV0")], [], kinds, set(), True)
    assert "platform stacks stay deployed" in p[2]
    assert cl.session_pairing([ev(50, "destroy", "Courtside-SiteV0")], [], kinds, {"Courtside-SiteV0"}, True) == []
    # kind falls back to the name prefix when no manifest knows the stack
    assert cl.session_pairing([ev(1, "deploy", "Session-Unknown")], [], {}, set(), True)


# ---------------------------------------------------------------- parameters and routes (fake lab)

def fake_lab(tmp_path, nn, stacks, templates, ts=None, py=None):
    lab = cl.Lab(nn)
    lab.manifest = {"stacks": stacks, "faults": [], "retires": []}
    d = tmp_path / "synth" / "clean"
    d.mkdir(parents=True)
    for sid, t in templates.items():
        (d / f"{sid}.template.json").write_text(json.dumps(t))
    lab.synth_dirs = {"clean": d}
    root = tmp_path / "ts"
    root.mkdir()
    for name, text in (ts or {}).items():
        (root / name).write_text(text)
    lab.ts_root = root
    files = []
    for name, text in (py or {}).items():
        f = tmp_path / name
        f.write_text(text)
        files.append(f)
    lab.py_files = files
    return lab


def ssm(name):
    return ("AWS::SSM::Parameter", {"Name": name, "Type": "String", "Value": "x"})


def test_params_reads_and_publishes(tmp_path):
    ts = {"stack.ts": (
        "readParam(this, PlatformParam.API_ID);\n"
        "readParam(this, 'network/vpc-id');\n"
        "readParam(this, 'lab02/secret-thing');\n"       # own private key: fine
        "readParam(this, 'lab05/other');\n"              # another lab's private key
        "readParam(this, 'made/up');\n"                  # not in the table
        "publishParam(this, 'api/id', x);\n"             # lab 0's key published by lab 2
    )}
    py = {"tool.py": "from labkit import platform_param\nplatform_param(s, 'scores/table')\nplatform_param(s, 'nope/key')\n"
                     "NAME = '/courtside/lab02/flag'\n"}
    published = {f"/courtside/{k}" for k, (lb, st) in cl.contract_params().items() if lb == "lab02"}
    published.discard("/courtside/network/vpc-cidr")      # one missing on purpose
    t = tpl(**{f"P{i}": ssm(n) for i, n in enumerate(sorted(published))})
    lab = fake_lab(tmp_path, "02", [{"id": "Courtside-Network", "region": "us-west-2", "kind": "platform"}],
                   {"Courtside-Network": t}, ts=ts, py=py)
    r = cl.check_params(lab).finish()
    msgs = [f"{i.text} :: {i.message}" for i in r.failures]
    joined = "\n".join(msgs)
    assert "lab05/other is another lab's private parameter" in joined
    assert "/courtside/made/up is not in the contract" in joined
    assert "/courtside/nope/key is not in the contract" in joined
    assert "published by lab00" in joined
    assert "must publish AWS::SSM::Parameter /courtside/network/vpc-cidr" in joined
    assert len(r.failures) == 5, msgs


def test_routes_and_panel(tmp_path):
    t = tpl(
        Get=("AWS::ApiGatewayV2::Route", {"RouteKey": "GET /api/plays/{game_id}", "ApiId": "a"}),
        Post=("AWS::ApiGatewayV2::Route", {"RouteKey": "POST /api/plays", "ApiId": "a"}),
        Bare=("AWS::ApiGatewayV2::Route", {"RouteKey": "GET /plays", "ApiId": "a", "AuthorizationType": "NONE"}),
    )
    lab = fake_lab(tmp_path, "05", [{"id": "Courtside-PlayByPlay", "region": "us-west-2", "kind": "platform"}],
                   {"Courtside-PlayByPlay": t})
    r = cl.check_routes(lab).finish()
    joined = "\n".join(f"{i.text} :: {i.message}" for i in r.failures)
    assert "GET /plays :: every route on the shared API starts with /api/" in joined
    assert "POST /api/plays AuthorizationType=NONE" in joined
    if not (cl.REPO / "src/web/panels/plays.js").exists():
        assert "the lab's panel does not exist" in joined
        assert "no fixture file" in joined
    assert "GET /api/plays/{game_id}" not in joined     # present, so not reported
