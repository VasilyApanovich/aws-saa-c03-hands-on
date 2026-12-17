# Lab contract

The rules every Courtside lab follows, whoever writes or checks it. Read this with `docs/authoring.md` (page components and voice) and your lab's section in `docs/course-outline.md`. The existing sketch in `site/modules/<slug>/lab.html` is the starting idea for your lab; this contract decides where the two differ.

The learner-facing version of the design is `site/modules/00-kickoff/project.html`.

## 1. The project: one platform that grows

Courtside is a real, working stats platform for a fictional basketball league, with one web address. It is **deployed once and extended by every lab**. After the last lab the learner owns a running personal project, not a set of finished exercises.

That only works inside a $20 monthly budget if the platform is split by how AWS bills:

| | **Platform stacks** | **Session stacks** |
|---|---|---|
| Stack name | `Courtside-<Name>` | `Session-<Name>` |
| Lifetime | Deployed by one lab, then left running for good | Deployed at the start of a sitting, destroyed at its end |
| May contain | Only things that cost nothing, or cents, while idle: Lambda, API Gateway, DynamoDB on-demand, S3, SNS, SQS, Step Functions, EventBridge, Firehose, Glue catalog, Athena, CloudFront, ECR, a VPC with gateway endpoints, Aurora Serverless v2 that pauses itself, a few alarms | Anything that bills by the hour or month for existing: NAT gateway, load balancer, EC2 instances, Fargate tasks, RDS Proxy, extra database instances, ElastiCache, interface endpoints, WAF web ACL, hosted zone, health checks |
| Tag | `billing=always-on` | `billing=session` |

Three rules keep this sound:

1. **One-way dependency.** A session stack may read from platform stacks. A platform stack never depends on a session stack, so the platform keeps working when every session stack is gone, and destroying a session stack can never be blocked.
2. **Additive.** A lab extends the platform by adding its own stacks and attaching to earlier ones (a route on the shared API, a subscription on the shared topic, a route in the shared route table). It does not edit another lab's stack. When a lab replaces something older, it deploys the new piece, proves it, then retires the old stack (Lab 8 retires the public version-0 site).
3. **Catch-up.** Every lab can be started from a known-good platform with one command, `python tools/courtside.py catchup NN`, which deploys the worked-answer version of everything earlier labs built. A broken earlier lab never blocks a later one.

The visible product is a static web app in `src/web/`. Each lab's feature appears there as a panel that lights up when its API route exists; before that the panel says which lab adds it.

## 2. What a lab is

- One learner (an experienced software engineer with some AWS exposure; visual and hands-on; wants the reason behind every step) follows the page from top to bottom, alone, in their own AWS account.
- **Core path: about 2 hours including deploy waits.** Anything beyond that is a **stretch** part: clearly labelled, optional, placed after the core parts and before the wrap-up, and never required by a core step or by a later lab.
- Every lab adds something to Courtside that still works after the sitting, has at least two break-and-fix exercises in the core path, and at least two moments where the learner writes the thing the exam shows (a policy, a route, a rule, a query), not only pastes it.
- A lab leaves the platform healthy. Whatever it broke on purpose is fixed and proven fixed before the wrap-up.

## 3. Design decisions (fixed)

| Decision | Rule | Reason |
|---|---|---|
| Account | All resources live in the member account `courtside-sandbox` (CLI profile `sandbox`). The management account (profile `default`) is used only for Organizations, account access, SCP and billing steps. `sandbox-breakglass` (an `OrganizationAccountAccessRole` hop from `default` into the sandbox) appears only in Lab 0's access step. | SCPs do not apply to the management account, and the project stays out of the paying account. |
| Regions | Home Region `us-west-2`. The only other Region is `us-east-1`. | The Lab 1 guardrail (SCP) denies every other Region. |
| Setup | Lab 0 Parts 0 and 1 install the tools, create the sandbox account, bootstrap CDK in both Regions and run `python tools/courtside.py init`. | Labs must be followable in order from a clean machine. |
| Shape | Platform stacks stay, session stacks go (section 1). | A working project inside the budget. |
| Wiring | Stacks find each other through SSM Parameter Store parameters under `/courtside/…` (section 5), never through CloudFormation exports or hard-coded ids. | Loose coupling, visible to tools, resolved at deploy time so synth works offline. Parameter Store is also exam material. |
| Public surface | Routes anyone can call are read-only and throttled, and read only from stores that bill per request (a table, an object). A public route never wakes a paused database, starts a query or launches anything; results that need those are computed by a tool with the learner's credentials and stored as a snapshot the route reads. Anything that writes needs IAM authorization (SigV4) or a later lab's sign-in. | The API stays up for months. It must not be an open write endpoint, and a stranger's requests must not be able to run up a bill. |
| Languages | Infrastructure: CDK in TypeScript, one app. Everything that executes (Lambda, EC2, containers, local tools): Python. The web app: plain HTML, CSS and JavaScript, no build step. | The learner's choice. |
| No Docker | No CDK bundling, no `DockerImageAsset`. Lab 4 builds its image in AWS with CodeBuild. Pure-Python dependencies are vendored by an explicit lab step (`pip install --target …`). | The learner's choice. |
| No domain | The product's address is its `cloudfront.net` name (from Lab 8). A real domain can only be a stretch. | Cost and setup time. |
| Tools decide | Each lab has `tools/labNN.py`, which makes real AWS API calls and reports what happened. It never tells the learner what their configuration says; it tries the thing. | Same principle as the Lab 1 referee. |
| Faults | A break-and-fix starts either from `npx cdk deploy … -c fault=<name>` or from `python tools/labNN.py break <name>` (a change through the API, with a matching restore). | The learner diagnoses a symptom with AWS's own tools instead of reading a diff. |
| Cost discipline | Every page states what its platform stacks cost per month when idle and what its session stacks burn per hour. Every lab ends by switching its session stacks off and running `python tools/courtside.py status`. | See budget above. |

## 4. Files: who owns what

For lab `NN` (two digits) with module slug `<slug>`, the author owns exactly these paths:

| Path | Holds |
|---|---|
| `site/modules/<slug>/lab.html` | The lab page (replace the sketch) |
| `infra/lib/labNN/**` | Stacks and constructs, plus `register.ts` |
| `infra/policies/labNN/**`, `infra/policies/labNN-solutions/**` | Policy JSON the learner edits, and worked answers |
| `src/labNN/**` | Runtime Python for this lab (Lambda handlers, workers) |
| `src/web/panels/<panel>.js`, `src/web/dev-fixtures/<panel>/**` | The lab's panel in the web app and its offline fixture data, if the lab has one (section 7) |
| `tools/labNN.py` (and `tools/labNN_*.py` if needed) | The lab's local tool |
| `tests/labNN/**` | pytest tests |
| `docs/review/labNN-build.md` | Author's notes (section 11) |

Shared and read-only for lab authors: `infra/bin/**`, `infra/lib/shared/**`, `infra/scripts/**`, `infra/package.json`, `infra/cdk.json`, `infra/tsconfig.json`, `src/stats_api/**`, `src/web/` apart from your own panel and fixtures, `tools/labkit.py`, `tools/courtside.py`, `tools/gamesim.py`, `tools/webdev.py`, `tools/check_lab.py`, `tools/check_boto_calls.py`, `site/assets/**`, every other lab's files, and `docs/**` apart from your own review note. If a shared piece lacks something you need, do not edit it: work around it inside your lab and list it under "Foundation requests" in your note.

You may **import** another lab's TypeScript construct when your lab reuses its shape (Labs 10 and 12 reuse Lab 3's fleet). Read it, import it, do not edit it. A lab whose construct will be reused exports it from a file of its own with documented props.

Several agents work in this repository at the same time. Never run a command that rewrites files outside your paths (no repo-wide formatters, no `npm install`, no `git` commands).

## 5. CDK rules

- Register stacks in `infra/lib/labNN/register.ts`:
  ```ts
  import * as cdk from 'aws-cdk-lib';
  import { LabContext } from '../shared/lab-context';
  export const faults = ['no-table-permission', 'bpa-on'] as const;
  export function register(app: cdk.App, ctx: LabContext): void { /* new ScoresStack(app, 'Courtside-Scores', { ctx }) */ }
  ```
  `infra/bin/app.ts` discovers every `lib/labNN/register.ts`. Do not edit `app.ts`.
- Every stack extends `LabStack` (`infra/lib/shared/lab-stack.ts`) and declares `kind: 'platform'` or `kind: 'session'`. The id must start with `Courtside-` or `Session-` to match. `LabStack` pins the stack to the sandbox account, sets the Region and applies the tags `project=courtside`, `lab=labNN`, `billing=always-on|session`.
- A platform stack may contain only what section 1 allows. If you are unsure whether a resource bills while idle, look it up; if it does, it belongs in a session stack.
- Alarms and dashboards have a small free allowance per account, shared by every lab. Outside Lab 10 (`Courtside-Ops`), a platform stack creates at most two alarms and no dashboard. A Kinesis data stream bills by the hour in either capacity mode, so it is always a session resource.
- **Wiring between stacks goes through Parameter Store** (`infra/lib/shared/platform.ts`): a stack publishes what others need with `publishParam(this, 'api/id', value)` (stored as `/courtside/api/id`) and reads with `readParam(this, 'api/id')`, which resolves at deploy time. Never use `Fn.importValue`, cross-stack object references between stacks of different labs, or hard-coded ids. The cross-lab parameters are fixed in the table below; code against them even if the producing lab is not written yet. Parameters only your own lab uses go under `/courtside/labNN/…`.
- Use the shared importers rather than rebuilding them: `importArena(this, 'Arena')` for the platform VPC and its subnets and route tables, `importPlatformApi(this, 'Api')` and `addApiRoute(…)` to attach a route to the shared HTTP API.
- An imported VPC (`importArena`) knows only what the parameters tell it. It returns `vpc`, `publicSubnets`, `privateSubnets`, `availabilityZones`, `vpcId`, `vpcCidr`, `publicSubnetIds`, `privateSubnetIds`, `publicRouteTableIds` and `privateRouteTableIds`, every list ordered [a, b]. It does not know about routes another stack added, so anything in a session stack that needs outbound access must depend explicitly on the routes that provide it; subnet CIDRs are unknown; and it works only in the home Region. A stack that reads a parameter sees a changed value only when it is redeployed.
- **Synth must work offline with no credentials and no `lab.config.json`.** So: no `fromLookup`, no `Vpc` with `maxAzs`, no `ec2.MachineImage.lookup` (use `latestAmazonLinux2023`), no hosted-zone lookups, no `valueFromLookup`.
- Read context only through `ctx`: `ctx.useSolutions` (`-c solutions=true`) and `ctx.hasFault('name')` (`-c fault=name`). Export every fault name in `faults`; an unknown name fails synth.
- Data survives; debris does not. Session stacks: everything `RemovalPolicy.DESTROY`. Platform stacks: also `RemovalPolicy.DESTROY` and `autoDeleteObjects` (this is a sandbox, and a full teardown must be possible), log groups with one-week retention, no deletion protection, no final snapshots. What `cdk destroy` cannot remove (an Object Lock bucket, a KMS key's waiting period) is handled by `tools/labNN.py cleanup`.
- Physical names where a page or tool needs them, prefixed `courtside-`. Bucket names include the account ID and Region. Everything a page or tool needs to find is a `CfnOutput` with a stable key, or a platform parameter.
- Where the lab teaches a policy (IAM, bucket, key, queue, endpoint), keep it as JSON under `infra/policies/labNN/`, load it with `PolicyFiles`, and put the worked answer in `infra/policies/labNN-solutions/`. Elsewhere CDK's `grant` helpers are fine, and the page says in one sentence what they generated.
- **Systems Manager without NAT.** Private instances reach Systems Manager either through `Session-Nat` (Lab 2) or through interface endpoints for `ssm`, `ssmmessages` and `ec2messages`. A VPC can hold only one set of those endpoints with private DNS on, so two session stacks that each create them cannot be deployed together. Lab 3 exports `FleetSsmEndpoints` for reuse; a lab with more than one instance-bearing session stack creates the endpoints once, and its tool checks for an existing set before a deploy and names its owner.
- EC2: Graviton `t4g` sizes, Amazon Linux 2023, IMDSv2 required, the `AmazonSSMManagedInstanceCore` policy, no key pairs, no SSH, no bastion.
- Lambda: Python, `LAB_PYTHON_RUNTIME`, ARM64, code from `src/labNN/<function>/` through `labFunction`.
- **Fresh-account quotas.** The sandbox is a new member account, and new accounts start with low quotas. Assume the On-Demand standard-instance quota may be as low as 5 vCPUs until the increase that Lab 0 requests is granted (every `t4g` size up to `large` has 2 vCPUs), and that the Lambda concurrency quota may be 10, in which case AWS refuses reserved and provisioned concurrency. So: never set reserved or provisioned concurrency in a stack; a page that uses either checks `aws lambda get-account-settings` first and has a branch for a low limit; a lab that needs more than 4 vCPUs of EC2 says so in Part 0 with the command that checks the quota, and still deploys within 4. Verify the current quota behaviour in AWS documentation before you state it on a page.
- Pinned versions are in `infra/package.json` (`aws-cdk-lib` 2.275.0). Use only constructs that exist in that version; check `infra/node_modules/aws-cdk-lib/` when unsure.

### Cross-lab platform parameters

| Parameter (`/courtside/…`) | Published by | Value |
|---|---|---|
| `api/id`, `api/url` | Lab 0, `Courtside-Scores` | The shared HTTP API: its id, and its base URL with no trailing slash |
| `scores/table` | Lab 0, `Courtside-Scores` | The scores table name. Partition key `game_id` (String) |
| `site/v0-bucket`, `site/v0-url` | Lab 0, `Courtside-SiteV0` | The version-0 public website bucket and its URL (retired in Lab 8) |
| `network/vpc-id`, `network/vpc-cidr`, `network/public-subnet-a`, `network/public-subnet-b`, `network/private-subnet-a`, `network/private-subnet-b`, `network/public-route-table-a`, `network/public-route-table-b`, `network/private-route-table-a`, `network/private-route-table-b` | Lab 2, `Courtside-Network` | The arena VPC. AZ a is `us-west-2a`, AZ b is `us-west-2b` |
| `image/repo-name`, `image/repo-uri` | Lab 4, `Courtside-Image` | The stats API's ECR repository |
| `plays/topic-arn`, `plays/table` | Lab 5, `Courtside-PlayByPlay` | The play-by-play SNS topic and the plays table |
| `film/bucket`, `film/index-table` | Lab 6, `Courtside-Film` | The film archive |
| `league/cluster-id`, `league/cluster-arn`, `league/secret-arn`, `league/security-group-id`, `league/database` | Lab 7, `Courtside-League` | The Aurora cluster |
| `edge/domain`, `edge/distribution-id`, `edge/site-bucket` | Lab 8, `Courtside-Edge` | The CloudFront front door and the private site bucket |
| `lake/bucket`, `lake/database`, `lake/workgroup` | Lab 11, `Courtside-Lake` | The shot-chart data lake |

### The shared API

One HTTP API, created in Lab 0, is the platform's only API. Later labs attach routes to it with `addApiRoute`. **Every route starts with `/api/`**, so the same paths work directly and, from Lab 8, behind CloudFront's `/api/*` behaviour.

| Route | Lab | Panel |
|---|---|---|
| `GET /api/scores`, `GET /api/scores/{game_id}`, `PUT /api/scores/{game_id}` (IAM) | 0 | `scoreboard` |
| `GET /api/stats`, `GET /api/stats/{team}`, `GET /api/whoami` | 4 | `stats` |
| `GET /api/plays/{game_id}` | 5 | `plays` |
| `GET /api/film` | 6 | `film` |
| `GET /api/standings`, `GET /api/teams/{team}` | 7 | `standings` |
| `GET /api/shots/zones` | 11 | `shots` |

Responses are JSON. A panel treats 404 on its route as "not built yet".

`window.COURTSIDE_CONFIG.api` in the deployed `config.js` stands in for the leading `/api` of every route: `<api/url>/api` on the version-0 site (Lab 0), and plain `/api` behind CloudFront (Lab 8).

### The scores table

Several labs read and write the scores table, so its items are fixed here. Partition key `game_id` (String), no sort key, on-demand capacity, point-in-time recovery on.

| Attribute | Type | Meaning |
|---|---|---|
| `game_id` | S | `g001` … `g024` from `gamesim.schedule()` |
| `date` | S | `YYYY-MM-DD` |
| `home`, `away` | S | Team ids (`falcons`, `comets`, `tide`, `pioneers`) |
| `home_score`, `away_score` | N | Current score |
| `status` | S | `scheduled`, `live` or `final` |
| `last_seq` | N | Sequence number of the last play applied; Lab 5's consumer writes only when the incoming play's `seq` is greater |
| `updated_at` | S | ISO 8601 time of the last write |

The shared stats service (on a fleet or on Fargate) reads any item through `GET /scores/<game_id>`, so a load balancer in front of it serves the same games the site shows. Its `PUT /scores/<game_id>` writes small items of its own (`score`, `updated_at`, `written_by`) and accepts only ids that start with `drill-`, so a public load balancer can never alter a real game. Drills and load tests use those ids, and `GET /api/scores` leaves them out. `GET /api/scores` returns `{ "games": [ … ] }` ordered by date then id.

### The play event

Lab 5's topic (`plays/topic-arn`) carries one message per play, and Lab 11 subscribes to it. The body is the `gamesim` event as JSON, unchanged (`game_id`, `seq`, `period`, `clock`, `team`, `player`, `type`, and for shots `zone`, `made`, `points`). Message attributes, for filter policies: `game_id` (String), `type` (String, for example `shot`), `team` (String, absent when the play has no team), `scoring` (String, `"true"` or `"false"`), `points` (Number, scoring plays only). Subscriptions use raw message delivery.

## 6. Python rules

- Runtime code: standard library plus boto3. Small, readable, typed where it helps, with a module docstring that says what the code is for.
- `tools/labNN.py`: `argparse` with subcommands; `--help` works with no credentials; built on `tools/labkit.py`. Read `labkit.py`'s docstrings before writing.
  - `env` prints `export NAME=value` lines from stack outputs and platform parameters, so a page can say `eval "$(python tools/labNN.py env)"`.
  - `check <part>` verifies a part by trying real calls and prints pass or fail with a hint. `check all` proves the lab's piece of the platform is healthy; the wrap-up runs it.
  - `catchup` performs, idempotently, every by-hand step of the core path whose result a later lab relies on (seed data, an index added with the CLI, a policy applied through the API), in its worked-answer form. `courtside.py catchup` calls it after deploying the lab's platform stacks with `-c solutions=true`. If the lab has no such steps, `catchup` still exists and says so.
  - `break <name>` and `restore <name>` for faults injected through the API.
  - `predestroy` (optional): makes this lab's session stacks safe to destroy and removes what the sitting made by hand outside any stack (a stopped recorder, a test volume, a restored table). Idempotent, quiet when nothing is deployed, takes the common arguments, never touches `Courtside-*` resources or their data. `courtside.py off` and `teardown` run it before destroying the lab's stacks (offered = a `predestroy` subparser in the tool); a failure is reported with the command and the destroy goes on.
  - Loops are bounded: simulators emit a fixed amount, load tests have a duration and a rate cap, with small defaults.
  - Never print a secret value.
- Tests: `tests/labNN/test_*.py`, pytest, no network. Use `botocore.stub.Stubber` for AWS calls; it validates request parameters against the service model.
- Shared data: `tools/gamesim.py` generates teams, rosters, games and play-by-play events deterministically. Use it instead of inventing new names.

## 7. The web app

`src/web/` is the product's front end: static files, no build step, served from S3 (the public version-0 site in Lab 0, CloudFront from Lab 8). Its shell loads one script per panel. `src/web/README.md` is the panel contract; read it before writing a panel.

- A lab with a row in the route table above owns `src/web/panels/<panel>.js`, which registers itself, probes its route, and renders into the element it is given. Until the route exists the shell shows "Not built yet: Lab N adds this".
- Give each panel fixture data under `src/web/dev-fixtures/<panel>/` so it can be opened offline with `python tools/webdev.py` (serves `src/web/` and answers `/api/…` from the fixtures).
- All panel files ship with the first site deploy. A lab therefore never republishes the web app; its panel lights up when the lab deploys its route.
- Keep it honest and small: a panel shows real data from the platform, has no dependencies, works at 380px wide, and follows the shell's CSS variables.

## 8. The lab page

Follow `site/modules/01-iam/lab.html` for structure and tone. In order:

1. Head: `data-page="lab"`, `<title>Lab: <name> · Module N · Courtside</title>`, eyebrow `Module N · Lab`, a lede, chips for time ("About 2 hours, plus stretch"), exam tasks, and `<li class="chip" data-steps-counter>0 steps done</li>`.
2. Until the lab has been run end to end on a real account, the verification callout, word for word (labs with stacks only; Lab 13 deploys nothing, so its page says in its own words how it was checked). Once it has been run, replace it with the second callout, word for word, and add the lab number to `RUN_LABS` in `tools/check_lab.py`:
   ```html
   <div class="callout trap"><span class="label">Not yet run end to end</span><p>This lab was checked without deploying it: the CDK stacks type-check and synthesize, including every fault variant; the templates pass cfn-lint; the Python compiles and its unit tests pass; the AWS CLI parsed every command on this page; and an independent reviewer walked the steps against the code. It has <strong>not</strong> been deployed to a real account. If a step behaves differently from what this page says, treat it as a bug in the lab, not in your understanding, and tell Claude what you saw.</p></div>
   ```
   ```html
   <div class="callout checkpoint"><span class="label">Verified</span><p>This lab has been run end to end on a real account.</p></div>
   ```
3. "What you build": one architecture SVG that shows what this lab adds and what it attaches to (draw earlier labs' pieces in the plain box style and this lab's in the accent style; mark session pieces). Then the lab map (`ul.lab-map`: each part with minutes and topics; stretch parts say "Stretch").
4. A cost callout with two lines: what this lab's platform stacks cost per month when idle, and what its session stacks burn per hour. Quote a price only if you checked it this session; otherwise describe it ("nothing while idle", "bills by the hour").
5. Part 0, "Start of every sitting": sign in (`aws login --profile default` and `aws login --profile sandbox`), activate the venv, confirm `aws sts get-caller-identity --profile sandbox` shows the sandbox account, then `python tools/courtside.py ready NN`, which checks that everything earlier labs built is in place and prints the catch-up command if it is not. (Lab 0 has no `ready` step.)
6. Core parts, then stretch parts, then the last part, whose `<h2>` says "Wrap up": prove the platform is healthy (`python tools/labNN.py check all`), destroy every session stack the page deployed, run `python tools/courtside.py status`, say what now stays running and what it costs, and "Say it back" (three to five retrieval questions in a `check-yourself` block).

Rules that make a page followable:

- Every command runs from the repository root, in zsh on macOS, with the venv active. Commands in `infra/` are written `(cd infra && npx cdk …)`.
- **Every `aws` command names its profile**: `--profile sandbox`, or `--profile default` for a management-account step. A bare `aws …` would hit the management account.
- CDK commands always pass `--profile sandbox` and name the stack.
- Every `Session-…` stack the page deploys is destroyed later on the same page, and the page says so at the moment it is deployed.
- **zsh is not bash.** Three things break pasted commands on this Mac. (1) zsh does not split an unquoted variable into words, so a variable that holds several ids arrives as one argument: never store several values in one variable and pass it as a list; put the `$(…)` inline, or use an array (`ids=($(…))` then `"${ids[@]}"`). (2) An interactive zsh does not treat `#` as a comment, so a code block the learner pastes must contain no comment lines and no trailing comments: say it in the prose instead. (3) Unquoted `[`, `]`, `?` and `*` are glob characters: always quote `--query` expressions and anything with brackets. (4) A colon straight after a variable name is a zsh modifier: `$ID:role` becomes the value plus `ole`, because `:r` means "remove the extension". Write `${ID}:role`.
- Shell variables are either set in the same code block or come from `eval "$(python tools/labNN.py env)"`. Each part that needs variables starts by re-deriving them, so a new terminal is never a dead end.
- Every step that changes something has an `expected` block or a checkpoint. Values that vary are `<placeholders>`. Field names and casing in expected output must match what the API really returns.
- When the lab changes what the product does, send the learner to look at it: `python tools/courtside.py open` prints the site's address.
- Say how long each wait is and give the learner something to read or predict meanwhile.
- Console steps say where to look (service, page, tab) and what to notice. Never depend on an exact button label.
- A break-and-fix has: how to break it, the symptom, which AWS tool shows the cause, a hint in a `reveal`, the answer in a second `reveal`, and a command that proves the fix.
- Step ids are `p<part>-s<step>` and unique. Stretch steps use `x<part>-s<step>`.
- No hex colours, no external resources, nothing in `site/assets/` changed.

## 9. Checked without deploying

Nobody deploys anything while building these labs. **Do not call AWS**: no `cdk deploy`, `cdk diff`, `cdk bootstrap`, no `aws` command that reaches the network, no boto3 call outside a Stubber. Do not install software (`brew`, global npm). `pip install` only into `.venv`, only when needed, and say so in your note.

What "checked" means for a lab, all of it run by `python tools/check_lab.py NN`:

1. TypeScript type-checks (`tsc --noEmit`), with no diagnostics in the lab's files.
2. `cdk synth` succeeds for the lab's stacks: clean, with `-c solutions=true`, and once per exported fault.
3. `cfn-lint` passes on every synthesized template (errors fail; warnings are listed).
4. Every Python file compiles; `pytest tests/labNN` passes; boto3 calls in `tools/labNN*.py` and `src/labNN/` name real operations and parameters.
5. The page is well formed and follows section 8; every file, stack, output key, fault and tool subcommand it names exists; every `aws` command on it names a profile and is accepted by the AWS CLI's own parser; every `--query` expression compiles; every session stack it deploys it also destroys.
6. No platform stack contains a resource type that bills while idle (the billing guard). Small monthly fees, such as a customer managed key or a secret, are listed as warnings and must be stated on the page.
7. The lab publishes every parameter the contract assigns to it and reads only parameters in the contract table or under its own `labNN/` prefix; its routes match the shared API table, start with `/api/`, and no public route writes; its panel and fixtures exist.

If `check_lab.py` reports something you believe is a false positive, do not bend the page to silence it. Record it in your note.

While other agents are mid-edit, the repo-wide `tsc` may show errors in other labs' files. Ignore those; `check_lab.py NN` only fails on yours.

## 10. Lab scopes

Time is the budget. If a part will not fit, move it to stretch and say so in your note; do not shrink the explanations. Reviewers timed the first four labs at 15 to 30 minutes over their authors' estimates, mostly in deploy and alarm waits, so plan the core path at about 1 h 45 on paper. "P:" lists platform stacks, "S:" session stacks.

### Lab 00 · The tip-off build (`00-kickoff`)
- P: `Courtside-Scores` (the scores table, a Python function, the shared HTTP API with the scores routes and throttling), `Courtside-SiteV0` (a public S3 website bucket serving `src/web/`, with a generated `config.js` that points at the API). Panel: `scoreboard`.
- Core: (0) toolchain: sign in, venv, `npm install`, `python tools/courtside.py doctor`. (1) The sandbox account: **move the steps from Lab 1 Part 1 here** (member account, OU, Identity Center assignment, `sandbox` profile), bootstrap CDK in both Regions, `python tools/courtside.py init`, and request the quota increases later labs need. (2) Read the stack and deploy `Courtside-Scores`; seed the season schedule and some results; call the API. (3) Deploy `Courtside-SiteV0` and open Courtside for the first time: the scoreboard is lit, every other panel says which lab adds it. (4) Break: the function's table permission (the learner edits `infra/policies/lab00/`). (5) Break: Block Public Access versus the bucket policy. (6) Wrap up: nothing bills by the hour; say what stays.
- Stretch: the CORS break; writing a score through the IAM-authorized route.
- Notes: the first lab, so explain `cdk bootstrap`, `cdk diff`, `cdk deploy` and where CloudFormation shows up.

### Lab 01 · The playbook vault (`01-iam`) — exists
- Not rewritten. A separate agent renames its stack to `Courtside-Vault` (a platform stack: it stays), replaces Parts 0–1 with a pre-flight that points to Lab 0, marks the presigned shortcut and heist levels 4–6 as stretch (they are now Parts 6 and 7), and brings the page in line with section 8.

### Lab 02 · The arena network (`02-vpc`)
- P: `Courtside-Network` (the arena VPC through `ArenaNetwork`: two AZs, public and private subnets, S3 and DynamoDB gateway endpoints, **no NAT gateway**; publishes the `network/…` parameters). S: `Session-Nat` (one NAT gateway in a public subnet plus the default routes in the private route tables, attached to the platform VPC), `Session-Probes` (two `t4g.nano` instances, one public, one private).
- Core: (1) by hand with the CLI: a VPC, one public and one private subnet, an internet gateway and route tables, tagged by hand, to see that "public" is only a route; delete it. (2) Deploy `Courtside-Network` and compare the template with what was typed. (3) `Session-Nat` and `Session-Probes` on; Session Manager into the private instance (the page installs the plugin with Homebrew; `labkit.run_command` is the fallback); outbound through NAT. (4) Security group references and a custom network ACL; break: the stateless return path. (5) The S3 gateway endpoint policy, written by the learner; then switch `Session-Nat` off and show the private instance still reaches S3; break: the wrong endpoint policy. (6) Wrap up: both session stacks off; the network stays and costs nothing.
- Stretch: flow logs to find the REJECT; Reachability Analyzer; the missing-route break.
- Notes: Part 0 also activates the `project`, `lab` and `billing` cost allocation tags in the management account (Lab 12 needs weeks of tagged data). `Session-Nat` is reused by any later lab whose instances need outbound access.

### Lab 03 · The stats API on an Auto Scaling group (`03-ec2`)
- S: `Session-Fleet` (in the arena VPC: a launch template running `src/stats_api` with `SCORES_TABLE` set to the platform table, an ALB, a target group, an Auto Scaling group across two AZs, min 2, max 4, target tracking on CPU). Export the fleet as a reusable construct with documented props; Labs 10 and 12 import it.
- Core: (1) `Session-Nat` on if the instances need it (decide and state the cost), then deploy `Session-Fleet`; the ALB serves the same scores the site shows. (2) Look around: launch template, target health, IMDSv2 from an instance. (3) Load until it scales out; why scale-in is slower. (4) Self-healing: terminate an instance; break: the zombie instance (EC2 versus ELB health checks). (5) Break: the wrong security group. (6) Wrap up: session stacks off. This lab adds capacity for a sitting, not a permanent piece: say so, and say why a fleet is the wrong thing to leave running for a project with this traffic.
- Stretch: a Spot mixed-instances policy; instance refresh; the flapping fleet (warm-up zero).

### Lab 04 · One stats API, three ways (`04-containers-lambda`)
- P: `Courtside-Stats` (the shared stats service on Lambda, a published version and a `live` alias, attached to the shared API under `/api/stats…` and `/api/whoami`), `Courtside-Image` (ECR repository with scan on push and a lifecycle rule, and a CodeBuild project that builds `src/stats_api` from an S3 source asset). S: `Session-Fargate` (ECS cluster, task definition with separate task and execution roles, a service of two tasks behind an ALB with target-tracking scaling; tasks in the arena VPC's public subnets with public IPs and a security group that admits only the ALB). Panel: `stats`.
- Core: (1) deploy `Courtside-Stats`; the stats panel lights up; cold starts read from the logs. (2) `Courtside-Image`; the learner starts the build and confirms the image. (3) `Session-Fargate`. (4) Load both and fill in a comparison table that also has an EC2 column from the learner's Lab 3 notes. (5) Break: the missing pull permission (execution role); break: throttling at the concurrency limit. (6) Wrap up: `Session-Fargate` off; the Lambda version is the one Courtside keeps, and the page says why.
- Stretch: provisioned concurrency; a function in the VPC with no way out, fixed with a gateway endpoint; `Session-Fleet` on for a live three-way run.

### Lab 05 · The play-by-play pipeline (`05-events`)
- P: `Courtside-PlayByPlay` (an SNS topic, three SQS queues: scoreboard, plays, notifications with a filter policy; a Lambda consumer per queue; the scoreboard consumer updates the platform scores table with idempotent conditional writes; a plays table and `GET /api/plays/{game_id}`; an EventBridge rule and a Step Functions workflow for the final whistle). Panel: `plays`.
- Core: (1) deploy. (2) Play a simulated game with `tools/lab05.py play` and watch the live site: the scoreboard moves and the play-by-play fills. (3) Break: the silent topic; the learner writes the queue policy. (4) Break: the poison play; dead-letter queue, alarm, redrive. (5) Visibility timeout shorter than processing: duplicates, and why the conditional write saves you. (6) Final whistle: the workflow waits for the league office's approval (task token). (7) Wrap up: nothing bills by the hour; the pipeline stays.
- Stretch: a FIFO variant; Cognito sign-in with a JWT authorizer for the scorer.

### Lab 06 · The game-film archive (`06-storage`)
- P: `Courtside-Film` (us-west-2: a versioned archive bucket with SSE-S3; a contracts bucket with Object Lock in governance mode; an upload indexer, S3 event to Lambda to an index table; `GET /api/film`), `Courtside-FilmReplica` (us-east-1: the replica bucket). Panel: `film`.
- Core: (1) deploy; upload a few small "films" with `tools/lab06.py upload`; the film panel lists them. (2) The learner writes the lifecycle configuration. (3) Delete a film and bring it back (delete markers, version ids). (4) Cross-Region replication to `us-east-1`; break: replication that copies nothing. (5) Object Lock; break: the administrator who cannot delete, then the bypass permission and a legal hold. (6) Wrap up: nothing bills by the hour; what the archive costs per month.
- Stretch: storage classes by hand; the silent-indexer break; presigned URLs; Batch Replication.
- Notes: lifecycle transitions run on AWS's schedule, not within a sitting. Say so, and show how to confirm the rules are in place. The customer managed key arrives in Lab 9; until then SSE-S3.

### Lab 07 · League database and standings (`07-databases`)
- P: `Courtside-League` (Aurora PostgreSQL Serverless v2 in the arena VPC's private subnets, minimum capacity zero so it pauses when idle, the Data API on, the master password kept by RDS in Secrets Manager; a Python function outside the VPC that answers `GET /api/standings` and `GET /api/teams/{team}` through the Data API; a DynamoDB games table for the index exercise). S: `Session-Proxy` (a reader instance, an RDS Proxy, and a Python function in the VPC that connects through the proxy or directly, for the failover experiment). Panel: `standings`.
- Core: (1) start `Courtside-League` deploying and work on DynamoDB while it creates; break: the missing index ("games on a date" answered by a Scan, with its consumed capacity), fixed by the learner adding a GSI with the CLI, and why an LSI cannot be added later. (2) Load teams, players and the finished games from the platform's scores table into Aurora through the Data API (`tools/lab07.py sync`), so the standings agree with the scoreboard; the standings panel lights up; what a paused database does to the first request, and why that is the right trade for this project. (3) `Session-Proxy` on; cluster versus reader endpoint. (4) Break: forced failover under load, through the proxy and direct, compared. (5) Wrap up: `Session-Proxy` off; confirm the cluster can pause.
- Stretch: S `Session-Cache` (ElastiCache Serverless for Valkey, a sorted-set leaderboard); S `Session-Dax` (DAX in front of the games table, GetItem timed direct and through DAX, then with strongly consistent reads); the connection storm; point-in-time recovery.
- Notes: the PostgreSQL driver for the in-VPC function is pure Python and vendored by a lab step. Verify the engine versions that support scaling to zero and what stops a cluster from pausing before stating either.

### Lab 08 · Courtside at the edge (`08-edge`)
- P: `Courtside-Edge` (a private site bucket holding `src/web/`, a CloudFront distribution with origin access control, a second origin for `/api/*` that is the shared API; `config.js` now points at `/api`). S: `Session-Dns` (a private hosted zone on the arena VPC, weighted records, a failover pair with a health check, and a probe Lambda function in the VPC that resolves a name many times). Retires `Courtside-SiteV0`.
- Core: (1) deploy `Courtside-Edge`; the learner writes the bucket policy; break: the distribution that gets AccessDenied until that policy is right, then try to bypass CloudFront. (2) Courtside's permanent address: open it over HTTPS, then retire version 0 (`cdk destroy Courtside-SiteV0`) and see the old public address die. (3) Break: stale scores on `/api/scores`; a cache policy with a short TTL versus an invalidation. (4) `Session-Dns` on: weighted, then failover with a health check, watched with `tools/lab08.py resolve`. (5) Wrap up: `Session-Dns` off.
- Stretch: the cache-key explosion; a CloudFront Function that normalises the query string; a real domain.
- Notes: CloudFront forwards only reads to the API (`GET`, `HEAD`, `OPTIONS`); signed writes keep going straight to the API's own address, because a SigV4 signature covers the host name. Distribution changes take minutes; plan the reading for those waits. A hosted zone deleted within 12 hours is not billed (verify before stating).

### Lab 09 · Lock down the scouting vault (`09-data-protection`)
- P: `Courtside-Scouting` (a customer managed key with rotation; a scouting-reports bucket with SSE-KMS, a bucket key and a deny on insecure transport). S: `Session-Waf` (a small REST API for score corrections with a WAF web ACL; WAF does not attach to HTTP APIs), `Session-Detectors` (a Config recorder limited to EBS volumes, its delivery bucket and the encrypted-volumes rule).
- Core: (1) deploy `Courtside-Scouting`. (2) Break: a cross-account read from the management account that the bucket policy allows and the key policy does not; the learner writes the key policy statement. (3) Rotate the league database's password now (the Lab 7 secret) and watch the version stages while the standings panel keeps working; compare with Parameter Store, which the platform already uses for wiring. (4) `Session-Waf` on; break: the noisy client, which the learner stops by writing a rate-based rule and tripping it with `tools/lab09.py burst`. (5) GuardDuty sample findings; `Session-Detectors` flags an unencrypted volume. (6) Wrap up: session stacks and detectors off; the key stays and has a monthly fee, with the command to schedule its deletion if the learner would rather not keep it.
- Stretch: re-encrypt the film archive with the key and see what replication then needs; Security Hub; reading Decrypt events in CloudTrail.
- Notes: never Shield Advanced.

### Lab 10 · Game day (`10-resilience`)
- P: `Courtside-Ops` (alarms on the platform's own signals, such as API errors, function errors and dead-letter queue depth, and one dashboard, kept inside the free allowance). S: `Session-GameDay` (Lab 3's fleet construct with a score-writing route to the platform table, and this lab's fault options).
- Core: (0) write down RTO and RPO targets first. (1) `Courtside-Ops` and `Session-GameDay` on; `tools/lab10.py drill` writes a numbered score every second and records every error: the gap is the RTO, the last surviving number is the RPO. (2) Drill: lose an AZ. (3) Drill: a bad write to the real scores table, then point-in-time recovery into a new table, compare, repair, delete the copy. (4) Break: single-AZ by accident. (5) Trace what an AZ loss does to every always-on piece of Courtside, tier by tier, and check each answer against the service's documentation. (6) Write the pilot-light plan for `us-east-1` from a template, then compare with a model answer. (7) Wrap up: session stack off; the alarms stay.
- Stretch: the health check that lies; a client with no retries; zonal shift; measuring an Aurora failover with `Session-Proxy`.

### Lab 11 · The shot-chart data lake (`11-analytics`)
- P: `Courtside-Lake` (a lake bucket; a Glue database and table; a Firehose stream that converts to Parquet under a date-partitioned prefix and keeps raw JSON under a second prefix; an SNS subscription that feeds shots from the play-by-play topic into the stream; an Athena workgroup with a scan limit; a function behind `GET /api/shots/zones` that reads a stored result and never runs a query itself; `tools/lab11.py publish`, run with the learner's credentials, runs the zone query in Athena and stores its answer). Panel: `shots`.
- Core: (1) deploy; replay games through the pipeline and bulk-load a season with `tools/lab11.py shoot`. (2) Run a crawler on both prefixes. (3) The same question three ways with `tools/lab11.py query`: JSON, Parquet, Parquet with a date filter; record data scanned. (4) Break: the missing partitions. (5) Break: the Firehose role without Glue access. (6) Publish the zone result; the shots panel lights up. (7) Wrap up: nothing bills by the hour.
- Stretch: Lake Formation column permissions; schema drift; Kinesis Data Streams in front of Firehose.

### Lab 12 · Cost audit and the Spot season simulation (`12-cost`)
- S: `Session-Waste` (planted waste attached to the arena VPC: a subnet of its own whose route table was never associated with the S3 gateway endpoint, so a worker's S3 traffic goes through a NAT gateway; an idle ALB; an oversized instance), `Session-Spot` (an Auto Scaling group with a mixed instances policy, a small On-Demand base and Spot across several types; a Python worker that simulates the rest of the season, checkpoints to S3 and survives an interruption).
- Core: (1) read the real bill for the weeks of labs: Cost Explorer by service, by the `lab` tag and by the `billing` tag, so always-on and session spending separate. (2) `Session-Waste` on; find the three wastes from CloudWatch metrics and fix each with the cheapest change that still meets its requirement. (3) A budget for the sandbox. (4) `Session-Spot`: run the simulation, interrupt it, watch it resume. (5) Work out what Courtside costs per month to keep, line by line, and decide what to trim. (6) Wrap up: every session stack off.
- Stretch: a budget action; Savings Plans recommendations; Cost Anomaly Detection; Compute Optimizer.
- Notes: billing lives in the management account. The Cost Explorer API charges per request; the console does not. In the arena VPC every existing route table already has the S3 endpoint's route, which is more specific than a default route to NAT, so the waste needs its own subnet and route table.

### Lab 13 · Capstone review (`13-exam`) — no stack
- About 90 minutes. An interactive worksheet over the platform as it now runs: for each component, three prompts (what it is, why this over the alternative, how it fails) with model answers in reveals and a self-rating saved with `SAA.store`; then "change one constraint", "lose an AZ" and "halve the budget"; then keeping it: what stays running after the exam, what it costs, and how to take everything down in order if the learner ever wants to. Written last, from the labs as built.

## 11. When you finish

Run `python tools/check_lab.py NN` until it passes. Write `docs/review/labNN-build.md` (under 60 lines): what you built (platform and session stacks, files, parameters published and read, routes, panel), how the core path adds up to two hours part by part, what moved to stretch and why, what your platform stacks cost while idle and why you believe it, every place the page states a fact you could not confirm, the deploy-time risks you see (things synth cannot prove), false positives from the checker, and foundation requests. Then report in under 200 words.

## 12. The cold-read check

A second agent, with no part in writing the lab, checks it. It reads the page from the top as the learner would and, for every step, answers:

1. Is everything this step needs already in place from an earlier step on this page, from an earlier lab's platform stacks, or from Lab 0 Parts 0–1?
2. Does every file, stack, output, parameter, fault, subcommand and variable the step names exist under exactly that name? Do the platform parameters this lab reads match what the producing lab publishes?
3. Trace the command into the code: does it do what the prose and the expected block say? Would the expected output really look like that?
4. Which claims depend on AWS behaviour that synth cannot prove (service limits, required combinations of properties, timing, eventual consistency, prices)? Check the risky ones against AWS documentation.
5. Does the break really produce the described symptom, and does the described fix really cure it? Is the platform healthy again afterwards?
6. Is anything that bills while idle inside a platform stack? Does the wrap-up destroy every session stack and undo everything done by hand?
7. Does `tools/labNN.py catchup` really reproduce what later labs rely on?
8. Does the core path fit in about two hours?

The checker runs `python tools/check_lab.py NN`, fixes what it finds inside the lab's own paths, re-runs the checks, and writes `docs/review/labNN-check.md`: what it verified, what it changed, and what cannot be known without deploying.

## 13. Foundation quick reference

The doc comments and docstrings in these files are the API. Read the ones you use before writing.

| File | What it gives you |
|---|---|
| `infra/lib/shared/lab-context.ts` | `LabContext` (`lab`, `homeEnv`, `secondEnv`, `useSolutions`, `fault`, `hasFault(name)`), `HOME_REGION`, `SECOND_REGION` |
| `infra/lib/shared/lab-stack.ts` | `LabStack(scope, id, { ctx, labId, kind: 'platform' \| 'session', description, region?: 'home' \| 'second' })`, `LAB_PYTHON_RUNTIME`, `LAB_LAMBDA_ARCH`, `SRC_ROOT`, `labLogGroup(scope, id, name?)`, `labFunction(scope, id, { source: 'labNN/fn', handler, … })` |
| `infra/lib/shared/platform.ts` | `publishParam(scope, key, value)`, `readParam(scope, key)`, the `PlatformParam` key constants, `importArena(scope, id)`, `importPlatformApi(scope, id)`, `addApiRoute(scope, id, { api, routeKey, handler, iamAuth? })` |
| `infra/lib/shared/arena-network.ts` | `ArenaNetwork` (the construct `Courtside-Network` uses; props `cidr`, `availabilityZones`, `natGateways: 0 \| 1`, `s3Endpoint`, `dynamoEndpoint`, `ssmEndpoints`, `flowLogs`, `publish`) |
| `infra/lib/shared/stats-api.ts` | `StatsApiCode`, `statsApiUserData(code, { port, compute, scoresTable, workMs, startupDelayS, healthDeep, extraEnv })`, `statsApiInstanceRole(scope, id, code)`, `STATS_API_SERVICE` |
| `infra/lib/shared/policy-files.ts`, `lab-role.ts` | `PolicyFiles` (policy JSON with `__PLACEHOLDERS__`, starter or solution) and `labRole` |
| `src/stats_api/` (see its README) | Routes `GET /health`, `/whoami`, `/stats`, `/stats/<team>?work_ms=`, `GET` and `PUT /scores/<game_id>` (body `{"score": int}`); env `PORT`, `COMPUTE`, `WORK_MS`, `SCORES_TABLE`, `HEALTH_DEEP`, `STARTUP_DELAY_S`, `PATH_PREFIX` (set to `/api` behind the shared API). Runs on Python 3.9 and later. `lambda_handler.handler` serves the same routes behind an HTTP API. |
| `src/web/` (see its README) | The web app shell, the panel contract, the fixture format |
| `tools/labkit.py` | `load_config`, `sandbox_session`, `management_session`, `stack_outputs`, `require_outputs`, `platform_param`, `platform_params`, `api_url`, `site_url`, `signed_request`, `print_env`, `Checklist`, `attempt`, `run_load`, `run_command`, `ssm_online`, `wait_until`, `empty_bucket`, `add_common_args`, `session_from_args`, `run_cli`, colour helpers, `die` |
| `tools/gamesim.py` | `TEAMS`, `TEAM_IDS`, `ZONES`, `schedule()`, `scheduled_game(id)`, `simulate_game(game_id, home, away, seed, tipoff=, poison=)`, `season_events`, `box_score`, `is_malformed`, `season_summary` |
| `tools/courtside.py` | `doctor`, `init`, `whoami`, `ready NN`, `catchup NN`, `solutions [NN on\|off]` (make a lab use its worked answers on every later deploy), `open`, `status`, `off` (destroy every session stack), `teardown` (everything, in order, on confirmation) |
| `tools/webdev.py` | Serves `src/web/` locally and answers `/api/…` from the fixtures |
| `tools/check_lab.py NN` | Every offline check in section 9. `--only` and `--skip` select checks; `-v` shows everything checked. |

Per-lab synth, safe to run while other agents work: `(cd infra && COURTSIDE_LABS=labNN npx cdk synth --app "npx tsx bin/app.ts" -q --output "${TMPDIR:-/tmp}/courtside-check/labNN/manual")`. Add `-c fault=<name>` or `-c solutions=true` as needed. Python: `.venv/bin/python` (boto3, pytest, cfn-lint, jmespath are installed).

## 14. What the first reviews found

Defects that independent review found in labs 0 to 12, none of which the offline checker could see. Check your own lab for each before you hand it in.

1. **A variable that holds several values.** zsh passes it as one argument (section 8). Lab 4 failed on `--tasks $STOPPED`.
2. **A claim about another lab's data that nobody traced.** Lab 3 promised to read real games through a service that expected a different item shape. When your lab reads something another lab writes, read the producing code if it exists; otherwise code to the contract's tables and say so in your note.
3. **A scaling or alarm story that the timings contradict.** A 60-second spike never fires a target-tracking alarm. Look up evaluation periods before you describe what the learner will watch.
4. **An expected block that drifted from the code.** Key order, status text and field names must come from the code or the service model, not from memory.
5. **A restore step that assumes an API call is harmless when there is nothing to undo.** Make `restore` and `catchup` look before they act.
6. **A change to IAM followed at once by the thing that depends on it.** Wait for propagation in the tool, and say so on the page.
7. **A check that passes while the platform is broken for a later lab.** `check all` must test what later labs rely on, not only what this lab shows.
8. **A fresh-account refusal.** New accounts can refuse CodeBuild builds, load balancers and Fargate capacity. Part 0 checks what the lab needs, and the page says what the refusal looks like.
9. **A public route that reaches something that bills when touched.** Lab 7's standings route queried Aurora directly, so any visitor woke the paused database. Public routes read snapshots (section 3, "Public surface").
10. **A worked answer that the next deploy takes away.** A learner who gives up and deploys with `-c solutions=true` loses the answer on the next plain deploy, which uses their own files again. Where a page offers the worked answer for a platform stack, it tells the learner to copy the answer into their own file, or to run `python tools/courtside.py solutions NN on`, which makes that lab use the worked answers on every later deploy.
11. **A check that a later lab invalidates.** Lab 0's `check all` tested the version-0 site, which Lab 8 retires, and a "route nobody has built" that Lab 4 builds. A lab's checks must hold for the platform as it will be after every later lab, so test what you own through the platform's current address (`labkit.site_url`, `labkit.api_url`) and never assert that something does not exist yet.
12. **macOS date arithmetic.** `date -v-1m -v1d` gives the wrong month on the 29th to 31st; set the day first (`-v1d -v-1m`).
13. **A stack that cannot be destroyed in the state the lab leaves it** (a running Config recorder; a load balancer the learner deleted by hand). Give the tool a `predestroy` step (section 6) and put the recovery on the page.
14. **A check that passes for the wrong reason.** Lab 9's TLS check read an SSE-KMS object over HTTP, which S3 refuses whatever the bucket policy says. Make the probe one that only the thing under test can refuse.
15. **Trust-policy conditions the service's documentation does not show** (`aws:SourceAccount` on roles assumed by Firehose, and by SNS for Firehose delivery). Use the documented form.
16. **Drills and waits shorter than the fix they measure, and promises of exact error codes or bodies.** State ranges, and what the tool's own timeout will show.
17. **Account-level defaults that change an exercise** (EBS encryption by default; an existing Config recorder). Preflight for them and say what the learner will see instead.
18. **A file the learner edits and the stack loads** (WAF rules, key policy statements). Validate it at synth with a message that names the entry, and never let it remove the statement that keeps the account in control of a key.
19. **Later labs see earlier labs' test data** (a drill shot whose `seq` is a millisecond timestamp). Types and filters must expect it.
20. **One spelling for boolean environment flags: `"1"`.** The shared CDK helper set `HEALTH_DEEP='true'` while the service tested for `"1"`.
