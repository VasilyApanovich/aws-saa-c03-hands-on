# Courtside: an SAA-C03 course you build as you study

A self-built study course for the **AWS Certified Solutions Architect – Associate (SAA-C03)** exam,
with hands-on labs that grow one system: **Courtside**, a stats platform for a fictional basketball league.
Lab 0 deploys a small scoreboard API; every later lab wires one exam pattern into the same platform
(IAM and SCPs, VPC design, EC2/Fargate/Lambda, events, storage, databases, CloudFront and WAF,
encryption, resilience, a data lake, cost controls).

I built this course with [Claude Code](https://claude.com/claude-code) and the [Agent Toolkit for AWS](https://aws.amazon.com/products/developer-tools/agent-toolkit-for-aws/) to prepare for SAA-C03,
and ran every lab in my own AWS account. It was my main study material, and I passed the exam in December 2026.

## Start here

- **Read the course online:** https://vasilyapanovich.github.io/aws-saa-c03-hands-on/ (nothing to install)
- **See what it teaches:** [the 14 modules and the exam domains they cover](#what-it-covers)
- **Do the labs, or customize the course:** clone this repository, then follow [Run the labs](#run-the-labs) or
  [Read the course locally](#read-the-course-locally-no-aws-needed)

![The course hub: modules by week, with your progress](docs/img/hub.png)

## What is inside

| Part | Where | What |
|---|---|---|
| Study site | `site/` | 14 modules. Each has a mental-model page, decision guides, a lab, a scenario quiz and a printable cheat sheet. Plain HTML, no build step. |
| Infrastructure | `infra/` | One AWS CDK app in TypeScript; `infra/lib/labNN/` per lab, `infra/policies/labNN/` holds the policy files you edit. |
| Runtime code | `src/` | Python Lambda handlers and services, plus the Courtside web app (`src/web/`). |
| Lab tooling | `tools/` | `courtside.py` (course-wide), `labNN.py` (deploy checks, break/fix drills), `check_lab.py` (offline checker), `webdev.py` (web app preview). |
| Tests | `tests/` | Offline pytest suites with every AWS call stubbed. |
| Organization policies | `org/` | The service control policies (SCPs) Lab 1 applies from the management account. |
| Notes | `docs/` | The rules every page and lab follows (`authoring.md`, `lab-contract.md`), the course outline, and build and review notes per lab (`review/`). |

Every module teaches with diagrams first, then asks scenario questions that explain why each wrong option is wrong:

| A mental-model page | A quiz question, answered |
|---|---|
| ![A concepts page with a NAT gateway diagram](docs/img/concepts.png) | ![A quiz question with the reason under every option](docs/img/quiz.png) |

## What it covers

AWS divides the exam into four domains: design **secure** (30% of the questions), **resilient** (26%),
**high-performing** (24%) and **cost-optimized** (20%) architectures. The modules follow technology areas,
and together they feed all four:

| # | Module | Covers | Exam domains |
|---|---|---|---|
| 0 | Kickoff | Exam format, a 30-question diagnostic, the first deploy | All four |
| 1 | IAM and multi-account | Policies, roles, STS, Organizations, SCPs | Secure |
| 2 | VPC networking | Subnets, routing, security groups, NAT, endpoints, hybrid links | Secure, High-performing, Cost-optimized |
| 3 | EC2, load balancing and Auto Scaling | Instance families, purchase options, load balancer types, scaling policies | Resilient, High-performing, Cost-optimized |
| 4 | Containers and Lambda | ECS, Fargate, EKS, Lambda | Resilient, High-performing, Cost-optimized |
| 5 | Events and APIs | SQS, SNS, EventBridge, Step Functions, API Gateway, Cognito | Secure, Resilient |
| 6 | Storage | S3, EBS, EFS, FSx, hybrid and transfer services | Secure, High-performing, Cost-optimized |
| 7 | Databases | RDS, Aurora, DynamoDB, ElastiCache, the purpose-built engines | Resilient, High-performing, Cost-optimized |
| 8 | DNS and edge | Route 53 routing policies, CloudFront, Global Accelerator | Resilient, High-performing, Cost-optimized |
| 9 | Data protection and threat detection | KMS, certificates, secrets, WAF and Shield, the detection services | Secure |
| 10 | Resilience and disaster recovery | High availability, RPO and RTO, the four recovery strategies | Resilient |
| 11 | Analytics and ingestion | Kinesis, Firehose, Glue, Athena, Lake Formation, Redshift | High-performing |
| 12 | Cost optimization and migration | Purchase options, storage and data-transfer costs, cost tools, migration services | Cost-optimized |
| 13 | Exam readiness | Timed practice, weak-area drills, a capstone review of Courtside as built | All four |

This course was enough for me to pass. Your starting point will differ, so check your own readiness with timed
practice exams from an independent question bank.

## Read the course locally (no AWS needed)

The course is [online](https://vasilyapanovich.github.io/aws-saa-c03-hands-on/). To read your own copy, for example while you do the labs:

```bash
python3 -m http.server 8765 --directory site
```

Open http://localhost:8765. Progress (pages done, quiz history, your exam date) is saved in your browser's
`localStorage` for that exact address, so always use the same host and port. The hub has
**Export progress** and **Import progress** buttons to move it to another browser or address.

**Make it your own.** The local copy is yours to change. Every page is a plain HTML file under `site/modules/`, so you
can add your own notes, reword an explanation, or write new quiz questions in a module's `quiz-data.js`. Save the file
and reload the page to see the change; there is no build step. `docs/authoring.md` describes how the pages are put together.

Preview the Courtside web app with fixture data:

```bash
python3 tools/webdev.py        # http://127.0.0.1:8770
```

## Run the labs

### Prerequisites

- An AWS account **used only for these labs**: ideally a member account in an AWS Organization
  (Lab 0 shows how to create one), never your production or employer account.
- AWS CLI v2, signed in with short-lived credentials (`aws login` or IAM Identity Center). Never create access keys.
- Python 3.10+, Node.js 20+ (for CDK), and `zsh` on macOS (the lab commands were written and run there).
- The sign-in steps in Labs 0 and 1 are written for an account that signs in with AWS Builder ID and `aws login`.
  If your organization uses IAM Identity Center instead, the ideas are the same but those steps differ: create an
  administrator role in the sandbox account your own way and name its CLI profile `sandbox`.

### One-time setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r tools/requirements.txt -r tools/requirements-dev.txt
(cd infra && npm install)
python tools/courtside.py doctor
```

Lab 0 (`site/modules/00-kickoff/lab.html`) then creates the sandbox account and its CLI profile,
bootstraps CDK in `us-west-2` and `us-east-1`, and runs `courtside.py init`, which writes your account IDs
to `infra/lab.config.json` (git-ignored).

### The lab loop

Each lab page walks you through **deploy → check → break → fix → tear down**:

| Step | Command |
|---|---|
| Make sure earlier labs are in place | `python tools/courtside.py ready NN` (or `catchup NN` to deploy the worked answers) |
| Deploy a stack | `(cd infra && npx cdk deploy <Stack> --profile sandbox)` |
| Prove it works with real calls | `python tools/labNN.py check all` |
| Break it on purpose, then fix it | the lab page names the drill (e.g. `python tools/labNN.py break …` and `restore`, in the labs that have them) |
| End the sitting | `python tools/courtside.py off`, then `python tools/courtside.py status` |
| Remove everything | `python tools/courtside.py teardown` |

## ⚠️ Cost and safety

The labs create real, billable AWS resources.

- **Use a dedicated sandbox account**, and create an AWS Budgets alert before you deploy anything. The course is planned around $20 a month.
- **Platform stacks** (`Courtside-*`) are designed to cost cents while idle (about $1.50–2.50/month with every lab done).
  **Session stacks** (`Session-*`: NAT gateway, load balancer, EC2, RDS Proxy, WAF) bill by the hour:
  a forgotten NAT gateway and load balancer cost about $50/month.
- **End every sitting** with `python tools/courtside.py off`, then `python tools/courtside.py status`
  (it exits non-zero while anything billed by the hour is still up).
- When you are done with the course, run `python tools/courtside.py teardown`.
- Labs are written for `us-west-2` (plus `us-east-1` for CloudFront certificates and one replica bucket).
- You are responsible for what runs in your account. Read each step before you run it.

## Branches

| Branch | Holds |
|---|---|
| `main` | The starter files: the policies and code you complete in each lab. Start here. |
| `progress` | `main` plus the worked answers for Labs 0–12, as deployed and verified. Compare with `git diff main progress -- <path>` when stuck. |

`courtside.py solutions NN on` deploys one lab from its worked answers without switching branches.

## How it was checked

- `python tools/check_lab.py NN` runs 11 offline checks per lab (type-check, `cdk synth` with and without answers,
  cfn-lint, Python tests, every CLI command on the page, the platform/session billing split, and more).
- `python -m pytest -q` runs the offline test suite (GitHub Actions runs it on `main`; on `progress` the tests that check the starter files fail by design).
- Labs 0–12 were deployed and run end to end in a sandbox account (December 2026). `docs/review/` has the
  build and review notes for each lab, and `docs/review/OPEN-ITEMS.md` lists known rough edges.

## Disclaimer

This is a personal study project. It is **not official AWS training material**, is not affiliated with or endorsed by
Amazon Web Services, and contains **no exam questions or exam content**: every quiz question was written for this course.
AWS service facts change; check the AWS documentation linked from each page. "AWS" and service names are trademarks
of Amazon.com, Inc. or its affiliates.

## Licence

Code (`infra/`, `src/`, `tools/`, `tests/`, `site/assets/`): [MIT](LICENSE).
Course text and diagrams (`site/`, except `site/assets/`, and `docs/`): [CC BY 4.0](LICENSE-content.md).

## Contributing

Found a factual error or a lab step that no longer works? Please open an issue. See [CONTRIBUTING.md](CONTRIBUTING.md).
