#!/usr/bin/env python3
"""lab01: the playbook vault's course-wide hooks. A thin wrapper around the referee.

The lab page talks to ``tools/referee.py`` (``seed``, ``check <part>``,
``heist <level>``): it is the lab's voice. This file gives the rest of the course
the commands every lab has (docs/lab-contract.md, section 6):

    python tools/lab01.py env           export lines: SANDBOX_ID, MGMT_ID, VAULT_BUCKET, AUDITOR_EXTERNAL_ID
    python tools/lab01.py check all     every referee check the core path leaves passing (the wrap-up runs it)
    python tools/lab01.py catchup       what later labs need when Lab 1 was skipped: the seed data
    python tools/lab01.py cleanup       before a full teardown: remove anything CloudFormation cannot

``check all`` covers the core path only: ``check vault``, ``check office``,
``check auditor``, ``check guardrail`` and heist levels 1 to 3. The stretch
checks (``check door`` in Part 6, heist levels 4 to 6 in Part 7) stay with the referee.

``catchup`` runs after ``python tools/courtside.py catchup NN`` has deployed
``Courtside-Vault`` with ``-c solutions=true``. It seeds the vault. It does not
touch the management account: the Region guardrail (an SCP on the Sandbox OU)
is not applied by catch-up. See ``cmd_catchup`` for why that is safe.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labkit  # noqa: E402
import referee  # noqa: E402
from labkit import bold, dim, green, red, yellow  # noqa: E402

VAULT_STACK = "Courtside-Vault"

# The referee checks the core path (Parts 2 to 5) must leave passing, in page order.
CORE_CHECKS = ("vault", "office", "auditor", "guardrail")
# The heist levels in the core path. Levels 4-6 are stretch.
CORE_LEVELS = (1, 2, 3)

BACKDOOR_ROLE = "heist-l5-junior-dev"
BACKDOOR_POLICY = "heist-backdoor"


# ---------------------------------------------------------------- env

def env_values(cfg: dict) -> dict:
    """The shell variables the page uses, all from infra/lab.config.json (no AWS calls)."""
    return {
        "SANDBOX_ID": cfg["sandboxAccountId"],
        "MGMT_ID": cfg["managementAccountId"],
        "VAULT_BUCKET": referee.vault_bucket(cfg),
        "AUDITOR_EXTERNAL_ID": cfg["auditorExternalId"],
    }


def cmd_env(args) -> int:
    labkit.print_env(env_values(labkit.load_config()))
    return 0


# ---------------------------------------------------------------- check all

def run_core(cfg: dict, me, checks=None, levels=None) -> list:
    """Run the core checks and heist levels; return ``[(name, failures)]`` in order.

    ``checks`` maps a part name to ``fn(cfg, me) -> failures`` and ``levels`` a
    level number to the same shape; both default to the referee's own tables.
    """
    checks = checks if checks is not None else referee.CHECKS
    levels = levels if levels is not None else referee.LEVELS
    results = []
    for part in CORE_CHECKS:
        results.append((f"check {part}", int(checks[part](cfg, me) or 0)))
    for level in CORE_LEVELS:
        results.append((f"heist {level}", int(levels[level](cfg, me) or 0)))
    return results


def summarise(results: list, out=None) -> int:
    """Print one line per referee run and return the exit status (0 when all held)."""
    out = out or sys.stdout
    print(file=out)
    print(bold("Lab 1 core path (Parts 2-5): is the vault healthy?"), file=out)
    bad = [name for name, failures in results if failures]
    for name, failures in results:
        mark = green("ok  ") if not failures else red("FAIL")
        print(f"  {mark}  referee {name}", file=out)
    print(file=out)
    if bad:
        print(red(f"{len(bad)} of {len(results)} failing: ") + ", ".join(bad), file=out)
        if "check guardrail" in bad:
            print(dim("  The guardrail is a management-account step (Part 4). If you reached this lab through "
                      "catch-up, it was never applied: see python tools/lab01.py catchup --help."), file=out)
        return 1
    print(green("The vault is healthy: every core check passes and heist levels 1-3 are held."), file=out)
    return 0


def cmd_check(args) -> int:
    cfg = referee.load_config()
    me = referee.operator_session(cfg)
    return summarise(run_core(cfg, me))


# ---------------------------------------------------------------- catchup

def cmd_catchup(args) -> int:
    """Seed the vault (idempotent: the same objects and rows every time).

    Not applied, on purpose: the Region guardrail SCP (Part 4). It lives in the
    management account, and a catch-up tool runs with the sandbox profile only.
    Nothing a later lab builds depends on it being there: every stack deploys to
    us-west-2 or us-east-1, which the guardrail allows. It only narrows what the
    sandbox may do; leaving it out takes nothing away from the platform.
    """
    print(bold("Lab 1 catch-up: seed the playbook vault"))
    print(dim(f"  ({VAULT_STACK} itself was deployed with the worked answers by courtside.py catchup.)"))
    code = referee.cmd_seed(args)
    print()
    print(yellow("Not applied by catch-up: ") + "the Region guardrail (Lab 1, Part 4).")
    print(dim("  It is a service control policy, created in the management account. Later labs deploy only to "
              "us-west-2 and us-east-1, so they work with or without it. Do Part 4 when you want the guardrail."))
    return code


# ---------------------------------------------------------------- cleanup

def remove_backdoor(iam) -> bool:
    """Delete the heist level 5 backdoor policy if an interrupted run left it. True when one was removed."""
    try:
        iam.delete_role_policy(RoleName=BACKDOOR_ROLE, PolicyName=BACKDOOR_POLICY)
        return True
    except labkit.ClientError as err:
        if labkit.error_code(err) == "NoSuchEntity":
            return False
        raise


def cmd_cleanup(args) -> int:
    """Before ``courtside.py teardown`` destroys Courtside-Vault: remove what CloudFormation did not create."""
    session = labkit.session_from_args(args)
    removed = remove_backdoor(session.client("iam"))
    if removed:
        print(f"Removed the leftover inline policy {BACKDOOR_POLICY} from {BACKDOOR_ROLE}.")
    else:
        print("Nothing to clean up in the sandbox: the vault bucket empties itself when its stack is destroyed.")
    print(dim("  Service control policies live in the management account and are not touched here. "
              "Lab 1's wrap-up already removed the vault guard; the Region guardrail is meant to stay."))
    return 0


# ---------------------------------------------------------------- entry point

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lab 1 (the playbook vault): env, check all, catchup, cleanup. "
                                     "The lab page itself uses tools/referee.py.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("env", help='export lines: eval "$(python tools/lab01.py env)"').set_defaults(run=cmd_env)
    p = sub.add_parser("check", help="all: every referee check the core path leaves passing")
    p.add_argument("part", choices=["all"])
    p.set_defaults(run=cmd_check)
    p = sub.add_parser("catchup", help="seed the vault after courtside.py catchup deployed it (no management-account steps)",
                       description=cmd_catchup.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.set_defaults(run=cmd_catchup)
    p = labkit.add_common_args(sub.add_parser("cleanup", help="remove leftovers CloudFormation cannot delete"))
    p.set_defaults(run=cmd_cleanup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
