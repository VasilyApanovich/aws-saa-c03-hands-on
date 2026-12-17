# Lab 02 cold-read check: the arena network

Reviewer had no part in writing the lab. Nothing was deployed and no AWS call was made.

## What I verified and how
- `check_lab.py 02 -v` passes before and after my changes. I read all 33 warnings: W3010 (named AZs, by contract design), W2001 (unused `importArena` parameters, shared code), W3005 (CDK auto-delete provider), and `$TAGS`/`$HAND_VPC` values the CLI check cannot resolve. None is a defect.
- Part 1, line by line. Every id variable is set earlier in the same block or in the recovery block, which re-derives all six by `Name` tag with `[0]`, so each variable holds one id. Deletion order is valid: deleting a subnet removes its association, then the route tables (the IGW route goes with the public one), then detach and delete the IGW, then the VPC. Expected outputs match the API shapes: `Return`, `AssociationId`, `AssociationState.State`, `MapPublicIpOnLaunch` False, 251 free addresses. zsh: no `#` comments in any pasted block; every bracketed `--query` is quoted; no variable holds several values.
- Synthesized templates: both gateway endpoints are associated with all four route tables, public and private. The ten `network/…` parameters match the contract table and `importArena`, name for name. `Session-Nat` uses only `importArena` and has no stack that depends on it, so it can be destroyed in any order.
- Network ACL break, traced rule by rule. Before the break: inbound 100 (TCP 443 from the VPC), inbound 120 (TCP 1024-65535 from 0.0.0.0/0), outbound 100 (443 to anywhere), outbound 110 (8080 to the VPC), outbound 120 (1024-65535 to the VPC). The break deletes inbound 120, so the feed reply (source port 8080) and the S3 reply (source port 443) are both dropped: the learner sees a timeout. Systems Manager survives. The private probe's traffic to the endpoints stays inside its own subnet, and the public probe uses inbound 100 and outbound 120, which the break leaves alone. DNS and IMDS are never filtered by an ACL.
- Worked endpoint policy, run through the tool's evaluator: it allows read and write on buckets the account owns (the CDK assets bucket included), reads on the AWS-owned buckets later labs need, and denies writes to any other account's bucket.
- `catchup` reaching into the management account. Kept: the contract names the tags as the by-hand step Lab 12 relies on. It activates only the three named keys, is idempotent, and catches `SystemExit` (signed out, no config) and any other error, printing "Skipped … run later" and exiting 0. It never prompts for a sign-in.

## Changes
- `lab.html`
  - Session Manager plugin: AWS's documented signed `.pkg` method (Apple silicon URL, `installer`, symlink, Intel variant). The Homebrew cask is offered only as a labelled community alternative.
  - The network ACL answer uses `--protocol 6`. The API documents a protocol number, and the check compares with "6".
  - Says that the public route tables carry the endpoint routes too, so the endpoint policy governs Lab 4's public-subnet tasks.
  - Explains why inbound rule 100 exists: it carries the public probe's Systems Manager traffic.
  - Worked answer adds `<region>-birdwatcher-prod` (Distributor) and notes that `s3:ResourceAccount` also works.
  - The hint names the CDK assets bucket and ECR layer bucket checks.
  - The wrap-up explains why the interface endpoints must be gone and shows the new checks.
  - The recovery block explains single-id variables and what to do with duplicates.
- `infra/policies/lab02-solutions/s3-endpoint.policy.json`: adds the birdwatcher bucket.
- `probes-stack.ts`: the swap file uses `dd` instead of `fallocate`, because swapon can reject a file with unwritten extents. Comments document that nothing is installed at boot and what rule 100 is for.
- `tools/lab02.py`
  - `judge_policy` also requires the CDK assets bucket (own account) and `prod-<region>-starport-layer-bucket`, and accepts `s3:ResourceAccount`. Without this, a learner policy that breaks Lab 3 or Lab 4 could pass.
  - `check all` adds two checks: no interface endpoints remain in the arena VPC, and the hand-built IGW is deleted.
  - Run Command timeout raised to 300 s when `packages` runs (the worst case was about 250 s against 200 s).
  - Hints corrected (step 1, and duplicates).
- `tests/lab02`: 3 new tests (11 in total): the worked answer passes, the `s3:ResourceAccount` spelling passes, a leftover endpoint fails. The fault test now expects 5 failures.

## Lookups (docs.aws.amazon.com unless noted)
- AL2023 repository bucket `al2023-repos-<region>-de612dc2`, reached through the S3 dual-stack hostname via a gateway endpoint: AWS Transform MGN network requirements, the EMR private-subnet policies, AL2023 live patching.
- ECR layer bucket `prod-<region>-starport-layer-bucket`: ECR user guide, "Minimum Amazon S3 Bucket Permissions".
- Systems Manager buckets (`amazon-ssm-`, `aws-ssm-`, `patch-baseline-snapshot-`, `-birdwatcher-prod`): SSM Agent technical details, "communications with AWS managed S3 buckets".
- `aws:ResourceAccount` and `s3:ResourceAccount` both work in endpoint policies, with a caveat for AWS-owned buckets: S3 PrivateLink guide and IAM global condition keys.
- ACLs are evaluated on entering and leaving a subnet, not within it, and never filter DNS, IMDS or DHCP: VPC user guide, network ACLs.
- Cost allocation tags take up to 24 h to appear and up to 24 h to activate, and can be activated in bulk with `UpdateCostAllocationTagsStatus`: Billing guide.
- Session Manager plugin, signed installer for macOS: SSM user guide. Cask `session-manager-plugin` 1.2.896.0 wraps the same AWS `.pkg`: formulae.brew.sh.

## Cannot be known without deploying (watch on the first run)
1. `dnf makecache` through the gateway endpoint on a `t4g.nano` with 512 MiB of swap: memory, and the 150 s limit.
2. Systems Manager registration through the endpoints only (`check probes` waits up to 4 min). Also whether any SSM traffic to S3 is refused by the learner's policy.
3. Deleting `SubnetNetworkAclAssociation` returns private subnet a to the default ACL. `check all` verifies it.
4. Whether `describe-security-groups` with the `aws:cloudformation:stack-name` filter returns the probe groups.
5. Reachability Analyzer's explanation shape for a missing route (`Explanations[].RouteTable.Id`), stretch only.
6. Timing: about 2 h 05 to 2 h 20 of core path. Part 3's deploy (6-8 min) and Part 5's three Network deploys plus the NAT destroy are the long waits.
7. Prices on the cost callout are us-east-1 figures the author did not check for us-west-2 (the page says so).

## Defects outside the lab's paths
- **Lab 12 (`Session-Waste`, "S3 traffic forced through a NAT gateway")**: in the arena VPC every route table has the S3 prefix-list route, which is more specific than `0.0.0.0/0`. S3 traffic can therefore never go through NAT there. Lab 12 needs its own VPC, or a non-S3 destination, to plant that waste.
- **`importArena` (shared)**: it creates CFN parameters for ids a stack never uses, which causes the W2001 noise. Dynamic references for those would remove it.
- **Contract section 10, Lab 02**: it says "the page installs the plugin with Homebrew". AWS documents only the `.pkg` and bundle installers. The page now leads with the `.pkg`.
- **Any later lab with interface endpoints**: a second set of endpoints for the same service with private DNS cannot be created in the same VPC. Labs that bring Systems Manager endpoints must never run alongside `Session-Probes`. Lab 2's wrap-up now proves none are left behind.
