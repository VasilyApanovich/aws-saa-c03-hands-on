# Lab 02 build note: the arena network

## What was built
- **Platform `Courtside-Network`** (`infra/lib/lab02/network-stack.ts`): `ArenaNetwork` with `publish: true`, `natGateways: 0`, S3 and DynamoDB gateway endpoints. S3 endpoint policy from `infra/policies/lab02/s3-endpoint.policy.json` (starter: the default full-access policy); worked answer in `lab02-solutions/` (own account via `aws:ResourceAccount`, plus `s3:GetObject` on AWS-owned buckets: `al2023-repos-<region>-de612dc2`, `prod-<region>-starport-layer-bucket`, `amazon-ssm-<region>`, `aws-ssm-<region>`, `patch-baseline-snapshot-<region>`). Outputs `VpcId`, `S3EndpointId`, `DynamoEndpointId`.
- **Publishes** exactly the ten `network/…` parameters (through `ArenaNetwork`); no lab02-only parameters. Reads none.
- **Session `Session-Nat`** (`nat-stack.ts`): EIP + NAT in public subnet a, `0.0.0.0/0` routes in both private route tables, only from `importArena`. Outputs `NatGatewayId`, `NatPublicIp`.
- **Session `Session-Probes`** (`probes-stack.ts`): two `t4g.nano` AL2023 arm64 (IMDSv2, SSM core policy, no key); public probe serves a score feed on :8080; private probe gets a 512 MB swap file for `dnf`. Three SSM interface endpoints (ssm, ssmmessages, ec2messages) in **private subnet a only**; a custom NACL on private subnet a; SG reference (public SG admits 8080 from private SG); probe bucket `courtside-lab02-probe-<acct>-<region>`; one-minute flow log on private subnet a to `/courtside/lab02/flow-logs`.
- **Faults**: `endpoint-wrong-bucket` (Courtside-Network, core), `missing-route` (Session-Nat, stretch). The NACL break is `tools/lab02.py break|restore stateless-return` (deletes inbound rule 120); the learner writes it back with `create-network-acl-entry`, so CloudFormation state stays consistent.
- **Trap design**: with NAT off the private probe reaches SSM through the interface endpoints. They sit in the probe's own subnet, so the NACL (which never filters intra-subnet traffic) cannot cut it off; the public probe's SSM traffic crosses the ACL on 443 in / ephemeral out, which the break leaves intact.
- **Tool** `tools/lab02.py`: `env`, `check hand|network|probes|filters|endpoint|tags|all`, `probe internet|feed|s3|packages|all` (Run Command), `break`/`restore`, `catchup`. Tests: `tests/lab02/` (8, Stubber + pure functions).
- **`catchup`**: activates the `project`, `lab`, `billing` cost allocation tags from the management profile, best effort, always exits 0 (Lab 12 relies on them). Nothing else: the policy is in CDK and `courtside.py catchup` deploys it with `-c solutions=true`.

## Two hours
P0 10 (incl. tags) · P1 20 (7 creates, check, 7 deletes) · P2 15 (3 min deploy) · P3 25 (6-8 min deploy, plugin, session) · P4 20 · P5 25 (NAT destroy ~2 min, two Network deploys ~1 min each) · P7 10 (off 3-5 min). About 125 min. Stretch (P6, ~30 min): flow-log REJECT, missing route + Reachability Analyzer.

## Idle cost
Courtside-Network: VPC, subnets, route tables, IGW, gateway endpoints, standard parameters: no hourly charge (checker's billing check agrees). Session: ~10 cents/hour, mostly NAT.

## Facts not confirmed this session
- Prices: interface endpoint ~$0.01/h per AZ came from third-party pages quoting us-east-1; NAT and IPv4 prices not checked for us-west-2. The page says "us-east-1 list prices, check".
- AL2023 repo bucket name and the own-account-only dnf 403 come from AWS re:Post, the EMR guide and a Classmethod test write-up (docs.aws.amazon.com AL2023 page did not render). Starport and SSM bucket names from the same write-up.
- `session-manager-plugin` cask exists (formulae.brew.sh); AWS docs document only the .pkg/bundle installer. Verify message text from memory.
- Cost tags: "up to 24 h to appear, up to 24 h to activate" confirmed. The exact `Errors` shape when a key is not yet known is unconfirmed; the page avoids depending on it.

## Deploy-time risks
- Deleting `AWS::EC2::SubnetNetworkAclAssociation` should return private subnet a to the default ACL; `check all` verifies and names the fix.
- `dnf makecache` on a nano with swap: memory and 150 s timeout untested; dualstack repo hostnames through the gateway endpoint reported working, not proven.
- SSM agent registration via endpoints only: allow 2-3 min after deploy (`check probes` waits 4 min).
- Interface-endpoint private DNS applies VPC-wide while Session-Probes is on; its SG admits 443 from the VPC CIDR so other session stacks are not locked out.
- Reachability Analyzer explanation shape (`Explanations[].RouteTable.Id`) for a missing route is assumed.
- Part 1 relies on deleting a subnet removing its route-table association before `delete-route-table`.

## Checker
`python tools/check_lab.py 02` passes. Warnings only: cfn-lint W2001 (unused `importArena` parameters), W3010 (hard-coded AZs, by design), W3005 (CDK auto-delete provider); the CLI check cannot validate `--tag-specifications` values built from `$TAGS` (warning).

## Foundation requests
- `importArena` creates CFN parameters for every subnet even when unused (W2001 noise); dynamic references for the unused ones would quiet it.
