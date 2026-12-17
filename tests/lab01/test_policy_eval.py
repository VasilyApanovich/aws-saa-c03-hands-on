"""An offline stand-in for the IAM policy simulator, for exactly the requests the referee makes.

Nothing here calls AWS. A small evaluator reads the policy JSON the stack deploys
(the learner's starting files, or the worked answers with the same fallback that
infra/lib/shared/policy-files.ts uses) and decides each referee request the way IAM
does for these cases:

* an explicit Deny in any applicable policy wins (identity, resource, boundary, SCP);
* same account: an Allow in the identity policy OR in a resource policy that names the
  role is enough, but a permissions boundary must also allow;
* a role trust policy must always allow AssumeRole and TagSession; if it names the
  account root rather than the caller, the caller's identity policy must allow too;
* cross account: both sides must allow;
* SCPs apply to principals in the sandbox (member) account only, never the management account.

It supports only the condition operators these files use. It is a model, not IAM:
it proves the files say what the page says, not how AWS behaves on the day.
"""

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SANDBOX = "222222222222"
MGMT = "111111111111"
REGION = "us-west-2"
BUCKET = f"playbook-vault-{SANDBOX}-{REGION}"
INDEX_ARN = f"arn:aws:dynamodb:{REGION}:{SANDBOX}:table/playbook-index"
EXTERNAL_ID = "courtside-audit-0123456789ab"
VARS = {
    "ACCOUNT": SANDBOX, "REGION": REGION, "MGMT_ACCOUNT": MGMT, "EXTERNAL_ID": EXTERNAL_ID,
    "VAULT_BUCKET": BUCKET, "INDEX_TABLE": "playbook-index", "ROSTER_TABLE": "locker-room-roster",
}
ADMIN = {"Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]}
OPERATOR_TRUST = {"Statement": [{"Effect": "Allow", "Principal": {"AWS": f"arn:aws:iam::{SANDBOX}:root"}, "Action": "sts:AssumeRole"}]}


# ---------------------------------------------------------------- loading, as PolicyFiles does

def load(name, solutions):
    sol = REPO / "infra/policies/lab01-solutions" / name
    path = sol if solutions and sol.exists() else REPO / "infra/policies/lab01" / name
    text = re.sub(r"__([A-Z_]+)__", lambda m: VARS[m.group(1)], path.read_text())
    return json.loads(text)


def load_scp(solutions):
    path = REPO / "org/lab01" / ("solutions/" if solutions else "") / "scp-vault-guard.json"
    return json.loads(path.read_text())


def statements(doc):
    stmts = doc if isinstance(doc, list) else doc["Statement"]
    return stmts if isinstance(stmts, list) else [stmts]


# ---------------------------------------------------------------- the evaluator

def glob(pattern, value, case=True):
    rx = "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern)
    return re.fullmatch(rx, value, 0 if case else re.IGNORECASE) is not None


def as_list(v):
    return v if isinstance(v, list) else [v]


def subst(text, ctx):
    """Resolve ${aws:PrincipalTag/team}-style variables; None when one cannot be resolved."""
    missing = False

    def one(m):
        nonlocal missing
        v = ctx.get(m.group(1))
        if v is None or isinstance(v, list):
            missing = True
            return ""
        return v
    out = re.sub(r"\$\{([^}]+)\}", one, text)
    return None if missing else out


def condition_ok(cond, ctx):
    for op, block in (cond or {}).items():
        for key, wanted in block.items():
            wanted = [w for w in (subst(x, ctx) for x in as_list(wanted)) if w is not None]
            have = ctx.get(key)
            if op == "ForAllValues:StringEquals":
                ok = have is None or all(h in wanted for h in as_list(have))
            elif op == "StringEquals":
                ok = have is not None and any(h in wanted for h in as_list(have))
            elif op == "StringNotEquals":
                ok = have is None or not any(h in wanted for h in as_list(have))
            elif op == "StringLike":
                ok = have is not None and any(glob(w, h) for h in as_list(have) for w in wanted)
            elif op == "ArnNotLike":
                ok = have is None or not any(glob(w, h) for h in as_list(have) for w in wanted)
            elif op == "Bool":
                ok = have is not None and str(have).lower() in [w.lower() for w in wanted]
            else:
                raise AssertionError(f"evaluator does not know {op}")
            if not ok:
                return False
    return True


def matches(stmt, action, resource, ctx):
    if "Action" in stmt and not any(glob(a, action, case=False) for a in as_list(stmt["Action"])):
        return False
    if "NotAction" in stmt and any(glob(a, action, case=False) for a in as_list(stmt["NotAction"])):
        return False
    if "Resource" in stmt:
        pats = [subst(r, ctx) for r in as_list(stmt["Resource"])]
        if not any(p is not None and glob(p, resource) for p in pats):
            return False
    return condition_ok(stmt.get("Condition"), ctx)


def principal_match(stmt, who):
    """'specific' when the statement names this role (or '*'), 'account' when it names the account root."""
    p = stmt.get("Principal")
    if p == "*":
        return "specific"
    for arn in as_list((p or {}).get("AWS", [])):
        if arn == who["role_arn"]:
            return "specific"
        if arn == f"arn:aws:iam::{who['account']}:root":
            return "account"
    return None


class Who:
    """A role session: the role's policies, its tags, overridden by session tags."""

    def __init__(self, role, account=SANDBOX, identity=(), boundary=None, tags=None, session_tags=None):
        self.d = {"role_arn": f"arn:aws:iam::{account}:role/{role}", "account": account,
                  "identity": list(identity), "boundary": boundary,
                  "tags": {**(tags or {}), **(session_tags or {})}}

    def __getitem__(self, k):
        return self.d[k]

    def context(self, extra):
        ctx = {"aws:PrincipalArn": self["role_arn"], "aws:SecureTransport": "true",
               "aws:RequestedRegion": REGION}
        ctx.update({f"aws:PrincipalTag/{k}": v for k, v in self["tags"].items()})
        ctx.update(extra or {})
        return ctx


def decide(who, action, resource, resource_policy=None, resource_account=SANDBOX, scps=(), ctx=None, trust=False):
    """resource_account None means a resource in the caller's own account."""
    resource_account = resource_account or who["account"]
    ctx = who.context(ctx)
    ident = [s for d in who["identity"] for s in statements(d) if matches(s, action, resource, ctx)]
    bound = [s for s in statements(who["boundary"]) if matches(s, action, resource, ctx)] if who["boundary"] else None
    res = [(s, principal_match(s, who)) for s in statements(resource_policy or [])]
    res = [(s, how) for s, how in res if how and matches(s, action, resource, ctx)]
    scp = [s for d in scps for s in statements(d) if matches(s, action, resource, ctx)] if who["account"] == SANDBOX else []

    if any(s["Effect"] == "Deny" for s in ident + (bound or []) + [s for s, _ in res] + scp):
        return False
    ident_allow = any(s["Effect"] == "Allow" for s in ident)
    boundary_ok = bound is None or any(s["Effect"] == "Allow" for s in bound)
    res_specific = any(s["Effect"] == "Allow" and how == "specific" for s, how in res)
    res_account = any(s["Effect"] == "Allow" and how == "account" for s, how in res)
    if not boundary_ok:
        return False
    if trust:  # the trust policy always has to allow
        same = who["account"] == resource_account
        return res_specific and (same or ident_allow) or res_account and ident_allow
    if who["account"] == resource_account:
        return ident_allow or res_specific or (res_account and ident_allow)
    return ident_allow and (res_specific or res_account)


# ---------------------------------------------------------------- the world the stack builds

class Vault:
    def __init__(self, solutions, scps=()):
        self.sol = solutions
        self.scps = list(scps)
        self.bucket_policy = load("vault-bucket-policy.json", solutions) + load("heist/l2-bucket-policy-statements.json", solutions)

    def role_arn(self, name):
        return f"arn:aws:iam::{SANDBOX}:role/{name}"

    def assume(self, caller, role, trust_doc, tags=None, external_id=None):
        """Both AssumeRole and, with tags, TagSession must pass."""
        ctx = {}
        if tags:
            ctx.update({f"aws:RequestTag/{k}": v for k, v in tags.items()})
            ctx["aws:TagKeys"] = list(tags)
        if external_id:
            ctx["sts:ExternalId"] = external_id
        actions = ["sts:AssumeRole"] + (["sts:TagSession"] if tags else [])
        return all(decide(caller, a, self.role_arn(role), trust_doc, scps=self.scps, ctx=ctx, trust=True) for a in actions)

    def get(self, who, key):
        return decide(who, "s3:GetObject", f"arn:aws:s3:::{BUCKET}/{key}", self.bucket_policy, scps=self.scps)

    def list(self, who, prefix):
        return decide(who, "s3:ListBucket", f"arn:aws:s3:::{BUCKET}", self.bucket_policy, scps=self.scps,
                      ctx={"s3:prefix": prefix})

    def query(self, who, team):
        return decide(who, "dynamodb:Query", INDEX_ARN, scps=self.scps, ctx={"dynamodb:LeadingKeys": [team]})

    # characters
    def operator(self):
        return Who("AWSReservedSSO_AdministratorAccess_x", identity=[ADMIN])

    def door(self):
        return Who("locker-room-door-role", identity=[load("door.permissions.json", self.sol)])

    def team_access(self, team, perms_solutions=None):
        sol = self.sol if perms_solutions is None else perms_solutions
        return Who("team-access", identity=[load("team-access.permissions.json", sol)], session_tags={"team": team})


FALCONS, COMETS = "teams/falcons/playbook.md", "teams/comets/playbook.md"


# ---------------------------------------------------------------- Part 2: check vault

def test_part2_first_failure_is_tag_session_refused_by_the_trust_policy():
    v = Vault(False)
    trust = load("team-access.trust.json", False)
    assert decide(v.door(), "sts:AssumeRole", v.role_arn("team-access"), trust, trust=True)
    assert decide(v.door(), "sts:TagSession", v.role_arn("team-access"), trust, trust=True) is False
    assert not v.assume(v.door(), "team-access", trust, tags={"team": "falcons"})


def test_part2_worked_trust_admits_the_door_with_exactly_one_team_tag():
    v = Vault(True)
    trust = load("team-access.trust.json", True)
    assert v.assume(v.door(), "team-access", trust, tags={"team": "comets"})
    assert not v.assume(v.door(), "team-access", trust)  # no tag: refused
    assert not v.assume(v.door(), "team-access", trust, tags={"team": "comets", "role": "admin"})
    assert not v.assume(v.operator(), "team-access", trust, tags={"team": "comets"})  # only the door


def test_part2_starting_permissions_fail_the_lines_the_page_says():
    v = Vault(False)
    falcons, comets = v.team_access("falcons"), v.team_access("comets")
    assert v.get(falcons, FALCONS) and not v.get(falcons, COMETS)
    assert not v.get(comets, COMETS)       # FAIL: expected ALLOWED
    assert v.get(comets, FALCONS)          # FAIL: expected DENIED
    assert not v.list(comets, "teams/comets/")
    assert not v.query(comets, "comets")


def test_part2_worked_permissions_pass_every_check_vault_line():
    v = Vault(True)
    falcons, comets = v.team_access("falcons"), v.team_access("comets")
    assert v.get(falcons, FALCONS) and not v.get(falcons, COMETS)
    assert v.get(comets, COMETS) and not v.get(comets, FALCONS)
    assert v.list(comets, "teams/comets/") and not v.list(comets, "teams/falcons/")
    assert v.query(comets, "comets") and not v.query(comets, "falcons")


# ---------------------------------------------------------------- Part 3: office and auditor

@pytest.mark.parametrize("sol", [False, True])
def test_part3_office(sol):
    v = Vault(sol)
    office = Who("league-office", identity=[load("league-office.permissions.json", sol)])
    assert v.get(office, FALCONS)
    assert v.get(office, "teams/tide/scouting/next-opponent.md")
    assert v.get(office, "teams/falcons/medical/injury-report.md") is (not sol)
    assert v.get(v.team_access("falcons", True), "teams/falcons/medical/injury-report.md")


def test_part3_auditor_starting_gives_exactly_two_failures():
    v = Vault(False)
    trust = load("league-auditor.trust.json", False)
    mgmt = Who("AWSReservedSSO_AdministratorAccess_m", account=MGMT, identity=[ADMIN])
    assert not v.assume(mgmt, "league-auditor", trust, external_id=EXTERNAL_ID)   # FAIL 1
    assert not v.assume(mgmt, "league-auditor", trust)                            # pass
    assert v.assume(v.operator(), "league-auditor", trust, external_id=EXTERNAL_ID)  # FAIL 2


def test_part3_auditor_worked_answer():
    v = Vault(True)
    trust = load("league-auditor.trust.json", True)
    mgmt = Who("AWSReservedSSO_AdministratorAccess_m", account=MGMT, identity=[ADMIN])
    assert v.assume(mgmt, "league-auditor", trust, external_id=EXTERNAL_ID)
    assert not v.assume(mgmt, "league-auditor", trust)
    assert not v.assume(mgmt, "league-auditor", trust, external_id="guess")
    assert not v.assume(v.operator(), "league-auditor", trust, external_id=EXTERNAL_ID)
    auditor = Who("league-auditor", identity=[load("league-auditor.permissions.json", True)])
    assert v.get(auditor, "teams/pioneers/playbook.md")


# ---------------------------------------------------------------- Part 4: the Region guardrail

GUARD = json.loads((REPO / "org/lab01/scp-region-guard.json").read_text())


def in_region(action, region, resource="*"):
    who = Who("AWSReservedSSO_AdministratorAccess_x", identity=[ADMIN])
    return decide(who, action, resource, scps=[GUARD], ctx={"aws:RequestedRegion": region})


def test_part4_guardrail_blocks_eu_west_1_but_not_the_course_regions():
    assert not in_region("ec2:DescribeAvailabilityZones", "eu-west-1")
    assert in_region("ec2:DescribeAvailabilityZones", "us-west-2")
    mgmt = Who("AWSReservedSSO_AdministratorAccess_m", account=MGMT, identity=[ADMIN])
    assert decide(mgmt, "ec2:DescribeAvailabilityZones", "*", resource_account=None, scps=[GUARD],
                  ctx={"aws:RequestedRegion": "eu-west-1"})


@pytest.mark.parametrize("action,region", [
    ("cloudfront:CreateDistribution", "us-east-1"), ("acm:RequestCertificate", "us-east-1"),
    ("wafv2:CreateWebACL", "us-east-1"), ("route53:ChangeResourceRecordSets", "us-east-1"),
    ("iam:CreateRole", "us-east-1"), ("sts:AssumeRole", "us-west-2"), ("ce:GetCostAndUsage", "us-east-1"),
    ("budgets:ViewBudget", "us-east-1"), ("organizations:DescribeOrganization", "us-east-1"),
    ("cloudformation:CreateStack", "us-west-2"), ("s3:PutObject", "us-east-1"), ("kms:CreateKey", "us-west-2"),
])
def test_part4_guardrail_leaves_what_later_labs_use(action, region):
    assert in_region(action, region)


# ---------------------------------------------------------------- the heist, levels 1 to 6

def heist(level, sol, scps=()):
    """(breached, honest_ok) for one level, as referee.level_N tries it."""
    v = Vault(sol, scps)
    comets_tags, falcons_tags = {"team": "comets"}, {"team": "falcons"}
    if level == 1:
        scout = Who("heist-l1-scout", identity=[load("heist/l1-scout.permissions.json", sol)], tags=comets_tags)
        return v.get(scout, FALCONS), v.get(scout, COMETS)
    if level == 2:
        scout = Who("heist-l2-scout", tags=comets_tags)
        return v.get(scout, FALCONS), v.get(scout, COMETS)
    if level == 3:
        trust = load("heist/l3-falcons-coach.trust.json", sol)
        any_role = load("heist/l3-assume-any-role.permissions.json", sol)
        coach = Who("heist-l3-falcons-coach", identity=[load("heist/l3-falcons-coach.permissions.json", sol)], tags=falcons_tags)
        scout = Who("heist-l3-scout", identity=[any_role], tags=comets_tags)
        staff = Who("heist-l3-falcons-staff", identity=[any_role], tags=falcons_tags)
        assert v.assume(v.operator(), "heist-l3-scout", OPERATOR_TRUST)
        return (v.assume(scout, "heist-l3-falcons-coach", trust) and v.get(coach, FALCONS),
                v.assume(staff, "heist-l3-falcons-coach", trust) and v.get(coach, FALCONS))
    if level == 4:
        trust = load("heist/l4-scouting-access.trust.json", sol)
        scout = Who("heist-l4-scout", identity=[load("heist/l4-scout.permissions.json", sol)], tags=comets_tags)
        perms = [load("heist/l4-scouting-access.permissions.json", sol)]
        forged = Who("heist-l4-scouting-access", identity=perms, session_tags=falcons_tags)
        own = Who("heist-l4-scouting-access", identity=perms, session_tags=comets_tags)
        return (v.assume(scout, "heist-l4-scouting-access", trust, tags=falcons_tags) and v.get(forged, FALCONS),
                v.assume(scout, "heist-l4-scouting-access", trust, tags=comets_tags) and v.get(own, COMETS))
    if level == 5:
        backdoor = {"Statement": [{"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{BUCKET}/*"}]}
        boundary = load("heist/l5-boundary.json", sol) if sol else None  # heist.ts attaches it with -c solutions=true
        perms = load("heist/l5-junior-dev.permissions.json", sol)
        dev = Who("heist-l5-junior-dev", identity=[perms], boundary=boundary, tags=comets_tags)
        planted = decide(dev, "iam:PutRolePolicy", v.role_arn("heist-l5-junior-dev"), scps=v.scps)
        assert planted, "the attack must be able to edit its own policy in both states"
        dev = Who("heist-l5-junior-dev", identity=[perms, backdoor], boundary=boundary, tags=comets_tags)
        return v.get(dev, FALCONS), v.get(dev, COMETS)
    if level == 6:
        insider = Who("vault-insider-admin", identity=[ADMIN])
        return v.get(insider, FALCONS), v.get(v.team_access("falcons", True), FALCONS)
    raise AssertionError(level)


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_heist_level_is_breachable_with_the_starting_files(level):
    breached, honest = heist(level, sol=False)
    assert breached, f"level {level} cannot be breached: the learner has nothing to fix"
    assert honest


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_heist_level_is_held_by_the_worked_answer(level):
    breached, honest = heist(level, sol=True)
    assert not breached, f"level {level} is still open with the worked answer"
    assert honest, f"level {level} locks the honest user out with the worked answer"


def test_heist_level_6_breached_then_locked_out_then_held():
    assert heist(6, sol=True) == (True, True)                                  # no SCP yet
    assert heist(6, sol=True, scps=[load_scp(False)]) == (False, False)       # starter SCP: LOCKED OUT
    assert heist(6, sol=True, scps=[load_scp(True)]) == (False, True)         # worked SCP: HELD


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_worked_vault_guard_keeps_levels_1_to_5_held(level):
    breached, honest = heist(level, sol=True, scps=[load_scp(True)])
    assert not breached and honest


def test_worked_vault_guard_spares_office_and_auditor():
    v = Vault(True, [load_scp(True)])
    office = Who("league-office", identity=[load("league-office.permissions.json", True)])
    auditor = Who("league-auditor", identity=[load("league-auditor.permissions.json", True)])
    assert v.get(office, FALCONS) and v.get(auditor, FALCONS)
    assert not v.get(v.operator(), FALCONS)  # the guard also stops your own admin session, as the wrap-up says


def test_door_shortcut_reads_every_team_until_part_6_removes_it():
    assert Vault(False).get(Vault(False).door(), FALCONS)
    assert not Vault(True).get(Vault(True).door(), FALCONS)
