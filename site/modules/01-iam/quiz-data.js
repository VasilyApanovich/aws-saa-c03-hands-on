/* Module 1 question bank: IAM and multi-account.
   Schema: see the header comment of site/assets/quiz.js.
   24 original scenario questions (18 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m01"] = {
  title: "IAM and multi-account",
  questions: [

    /* ---------- Policy evaluation ---------- */

    {
      id: "m01-q01",
      task: "1.1",
      topic: "Policy evaluation",
      qualifier: "",
      stem: "<p>After a coach deleted a season of playbooks by mistake, Courtside added a statement to the bucket policy of <code>courtside-playbook-vault</code>: effect <code>Deny</code>, principal <code>*</code>, action <code>s3:DeleteObject</code>, on every object in the bucket.</p>" +
        "<p>The league office now wants a nightly job to remove expired files under the <code>drafts/</code> prefix. The job runs in the same account as the IAM role <code>vault-cleanup</code>, whose identity-based policy allows <code>s3:DeleteObject</code> on <code>drafts/*</code> only. Every delete fails with <code>AccessDenied</code>. Nobody else may gain the ability to delete from the bucket.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Edit the <code>Deny</code> statement so that it exempts the <code>vault-cleanup</code> role, for example with a condition on <code>aws:PrincipalArn</code>.",
          correct: true,
          why: "An explicit Deny in any policy that applies to a request settles the request: no Allow, wherever it is written, can win against it. So the only fix is to stop the Deny from matching this request. A condition such as <code>ArnNotEquals</code> on <code>aws:PrincipalArn</code> exempts the one role. The bucket policy then no longer denies it, its own identity-based policy still limits it to <code>drafts/*</code>, and everyone else is still caught by the Deny."
        },
        {
          text: "Add an <code>Allow</code> statement to the bucket policy that lets the <code>vault-cleanup</code> role delete objects under the <code>drafts/</code> prefix.",
          correct: false,
          why: "The role is already allowed by its identity-based policy, so a second Allow adds nothing. The request still matches the Deny statement, and an explicit Deny beats every Allow, including one in the same policy. Policies are not read top to bottom with the last or the most specific statement winning."
        },
        {
          text: "Attach the AWS managed policy <code>AmazonS3FullAccess</code> to the <code>vault-cleanup</code> role so that it holds every S3 permission on the bucket.",
          correct: false,
          why: "A wider Allow is still an Allow. The job is not short of a permission; it is hitting a Deny. This change would hand the job far more than it needs and leave the error exactly as it is."
        },
        {
          text: "Create a second role in the same account that is used only for deletions, and have the job assume that role before it deletes any object.",
          correct: false,
          why: "Switching identity helps only when a Deny is tied to one identity. This Deny names principal <code>*</code>, so it matches whichever role makes the request. A new role would fail in the same way."
        }
      ],
      decider: "<b>Effect Deny, principal *</b> in the bucket policy. The job already has an Allow, so the failure can only come from the explicit Deny, and the only way past an explicit Deny is to change the statement so that it stops matching the request.",
      takeaway: "An explicit Deny in any applicable policy beats every Allow in every policy. You never fix it by adding permissions; you fix it by narrowing the Deny.",
      refs: [
        { label: "IAM User Guide: Policy evaluation logic", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html" }
      ]
    },

    {
      id: "m01-q02",
      task: "1.1",
      topic: "Policy evaluation",
      qualifier: "",
      stem: "<p>Courtside runs in a single AWS account. The league's auditor works through the IAM role <code>league-auditor</code> in that account. The role has one identity-based policy, which allows only AWS CloudTrail read actions, and it has no permissions boundary.</p>" +
        "<p>The auditor must read objects in the <code>courtside-playbook-vault</code> bucket by Friday. The objects use server-side encryption with Amazon S3 managed keys (SSE-S3). Changes to IAM roles and their policies go through a release pipeline that takes two weeks. The security team can edit bucket policies the same day.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Add a statement to the bucket policy that allows <code>s3:GetObject</code> and <code>s3:ListBucket</code> to the <code>league-auditor</code> role. Make no IAM change.",
          correct: true,
          why: "The role and the bucket are in the same account. There, AWS adds identity-based and resource-based policies together: an Allow in either one is enough, as long as nothing explicitly denies the request. A bucket policy that names the role therefore grants the access on its own, and the security team can add it today. (A permissions boundary on the role would still cap a grant like this, which is why the scenario says there is none.)"
        },
        {
          text: "Add the bucket policy statement now, and submit a matching identity-based policy for the role, because access needs an <code>Allow</code> on both sides.",
          correct: false,
          why: "Both sides must allow only when the caller and the resource are in different accounts, because then two account owners each have to agree. Inside one account there is one owner, so one Allow is enough. This option waits two weeks for a policy that is not needed."
        },
        {
          text: "Set a permissions boundary on the <code>league-auditor</code> role that allows <code>s3:GetObject</code> and <code>s3:ListBucket</code> on the playbook vault bucket.",
          correct: false,
          why: "A permissions boundary never grants anything. It is a ceiling: the role can use only what its identity-based policy allows and the boundary also allows. Adding one here could only shrink what the role can do, and it is an IAM change that would wait for the pipeline."
        },
        {
          text: "Create an organization, and attach a service control policy (SCP) to the account that allows <code>s3:GetObject</code> on the playbook vault bucket.",
          correct: false,
          why: "A service control policy filters what the principals of an account may use; it never grants a permission. An SCP that allows S3 leaves the auditor where it started, with no Allow for S3 anywhere. An account that creates an organization also becomes its management account, which SCPs do not affect at all."
        }
      ],
      decider: "<b>A single AWS account</b>, together with <b>no permissions boundary</b>. Same account means one Allow is enough, and the bucket policy is the one the security team can change before Friday.",
      takeaway: "Same account: identity-based and resource-based policies are added together, so a resource-based policy alone can grant access. Different accounts: both sides must allow.",
      refs: [
        { label: "IAM User Guide: Policies and permissions (resource-based policies)", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies.html" },
        { label: "IAM User Guide: Policy evaluation logic", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html" }
      ]
    },

    {
      id: "m01-q03",
      task: "1.1",
      topic: "Policy evaluation",
      qualifier: "least privilege",
      stem: "<p>At Pinecrest Labs, developers may attach any managed policy to the IAM roles of their own applications. Every application role carries the permissions boundary <code>AppBoundary</code>, which allows all Amazon S3 and Amazon DynamoDB actions and nothing else. Developers cannot edit or remove a boundary.</p>" +
        "<p>To get past an error, a developer attached <code>AdministratorAccess</code> to the role <code>orders-app</code>. The application now needs to call <code>sqs:SendMessage</code> on a queue in the same account, and the call fails with <code>AccessDenied</code>. The security team has approved Amazon SQS for application roles, and wants every role to stay limited to the approved services, in line with least privilege.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Ask the security team to add <code>sqs:SendMessage</code> on the queue to <code>AppBoundary</code>, and leave the role as it is.",
          correct: true,
          why: "A role with a boundary can use only what its identity-based policies allow <i>and</i> the boundary allows. <code>AdministratorAccess</code> already covers SQS, so the identity side is satisfied; the boundary is the side that says no. Adding the action to the boundary makes both sides agree. It also shows what the boundary has been doing all along: the administrator policy the developer granted themselves was only ever worth S3 and DynamoDB."
        },
        {
          text: "Attach the AWS managed policy <code>AmazonSQSFullAccess</code> to <code>orders-app</code>, so that the role holds an explicit permission for SQS.",
          correct: false,
          why: "The role already has an Allow for every SQS action through <code>AdministratorAccess</code>. Effective permissions are the overlap with the boundary, and the boundary has no SQS in it. Adding more to the identity side cannot widen an overlap that is limited by the other side."
        },
        {
          text: "Add a statement to the queue's resource-based policy that allows <code>sqs:SendMessage</code> to the ARN of the <code>orders-app</code> role.",
          correct: false,
          why: "This is the tempting one, because in the same account a resource-based policy can normally grant access by itself. A role with a boundary is the exception: a grant made to a role ARN is still limited by that role's permissions boundary. (A grant made directly to an IAM user ARN is not limited this way; a grant to a role is.)"
        },
        {
          text: "Remove <code>AppBoundary</code> from <code>orders-app</code>, because the boundary is the policy that is blocking the call to SQS.",
          correct: false,
          why: "The diagnosis is right, and the call would start working. But the boundary is the only thing standing between this role and the <code>AdministratorAccess</code> policy the developer attached. Remove it and the role becomes a full administrator, which is the opposite of staying limited to approved services."
        }
      ],
      decider: "<b>Every application role carries the permissions boundary</b>, and <b>stay limited to the approved services</b>. The identity side already allows everything, so the missing Allow is in the boundary, and the boundary has to stay.",
      takeaway: "A permissions boundary never grants; effective permissions are the identity-based policies <i>intersected</i> with the boundary. Whatever a developer attaches, the role gets only the overlap.",
      refs: [
        { label: "IAM User Guide: Permissions boundaries for IAM entities", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html" }
      ]
    },

    {
      id: "m01-q04",
      task: "1.1",
      topic: "Policy evaluation",
      qualifier: "",
      stem: "<p>Tessellate Games has 20 member accounts in one organization in AWS Organizations. Each product team has the <code>AdministratorAccess</code> policy in its own account and should keep it.</p>" +
        "<p>The security team requires that nobody in a member account, including the team administrators and the account's root user, can stop the account's AWS CloudTrail trail or change the account-level S3 Block Public Access settings.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Attach a service control policy (SCP) to the organization root that denies the CloudTrail and S3 actions that make those changes.",
          correct: true,
          why: "An SCP sits above everything inside a member account. Here it would deny <code>cloudtrail:StopLogging</code>, <code>cloudtrail:DeleteTrail</code> and <code>s3:PutAccountPublicAccessBlock</code>. Every request from a principal in the account, including an administrator role and the member account's root user, has to pass the SCPs, and an explicit Deny there cannot be overridden by any policy in the account. The teams cannot edit it either, because SCPs are managed from the organization, not from the member account. Everything the SCP does not deny still works, so the teams keep the rest of their administrator rights."
        },
        {
          text: "Attach a customer managed IAM policy with a <code>Deny</code> for those actions to the administrator role in every member account.",
          correct: false,
          why: "The Deny would work until someone removed it. An administrator has full IAM permissions in the account, so they can detach the policy or create a new role without it. And you cannot attach an identity-based policy to the root user at all, so the root user is never covered."
        },
        {
          text: "Set a permissions boundary that excludes those actions on every IAM role in every member account, and keep it in place with automation.",
          correct: false,
          why: "A boundary limits the role it is set on, but it is an IAM setting inside the account, and an administrator can remove it or create a role that has none. A boundary also cannot be set on the root user. A control that the people it restricts can take off does not meet the requirement."
        },
        {
          text: "Deploy AWS Config rules in every member account that detect the two changes and trigger automatic remediation to restore the settings.",
          correct: false,
          why: "This is a detective control: it notices a change after it has happened and then repairs it. The requirement is that nobody <i>can</i> make the change. Between the change and the repair, the trail is stopped or the account setting is open."
        }
      ],
      decider: "<b>Including the team administrators and the account's root user.</b> Only a control that lives outside the member account can bind its administrators, and only an SCP reaches a member account's root user.",
      takeaway: "An SCP caps every principal in a member account, root user included, and no policy inside the account can override it. <code>AdministratorAccess</code> in a member account means &quot;everything the SCPs still allow&quot;.",
      refs: [
        { label: "AWS Organizations User Guide: Service control policies (SCPs)", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html" }
      ]
    },

    /* ---------- Roles and STS ---------- */

    {
      id: "m01-q05",
      task: "1.2",
      topic: "Roles and STS",
      qualifier: "",
      stem: "<p>A security audit at Harbor Lane Logistics finds IAM user access keys in two places: in a configuration file on the Amazon EC2 instances that run the shipment-tracking application, and on a server in the company's own data center that uploads nightly backups to Amazon S3.</p>" +
        "<p>The data center already runs a private certificate authority (CA) that issues an X.509 certificate to each server. The company wants no long-term AWS credentials left in either workload.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        {
          text: "Create an IAM role for the tracking application, attach it to the EC2 instances through an instance profile, and delete the access key from the instances.",
          correct: true,
          why: "An instance profile hands the role to the instance. The AWS SDK then fetches temporary credentials for that role from the instance metadata service, and they are replaced automatically before they expire. Nothing secret is stored on disk, so there is nothing to leak or rotate. This is half of the answer: it covers the workload that runs on EC2."
        },
        {
          text: "Register the company CA as a trust anchor in IAM Roles Anywhere, and have the backup server use its certificate to obtain temporary credentials for an IAM role.",
          correct: true,
          why: "The data center server is not an EC2 instance, so it has no instance profile to lean on. IAM Roles Anywhere fills that gap: a workload outside AWS proves who it is with an X.509 certificate from a CA that you registered as a trust anchor, and receives temporary credentials for a role in return. The company already issues those certificates, so the access key can go."
        },
        {
          text: "Store both access keys in AWS Secrets Manager with automatic rotation every 30 days, and have each workload fetch its current key when it starts.",
          correct: false,
          why: "A rotated access key is still a long-term credential; it just changes more often. There is also a bootstrap problem: to call Secrets Manager, each workload needs AWS credentials in the first place. On EC2 those would come from a role, at which point the stored key serves no purpose."
        },
        {
          text: "Create an instance profile for the data center server and attach the backup role to it, so that the server receives credentials that rotate automatically.",
          correct: false,
          why: "An instance profile delivers credentials through the EC2 instance metadata service, which exists only on EC2 instances. A server in your own data center cannot be given one. The idea is right (use a role), but the way to deliver a role to a machine outside AWS is IAM Roles Anywhere."
        },
        {
          text: "Replace the shared keys with one IAM user per workload, give each user a least-privilege policy, and rotate each user's access key with a scheduled script.",
          correct: false,
          why: "Least privilege and rotation are both good habits, but each IAM user still has an access key that lives until someone deletes it. The requirement is no long-term credentials at all, not better-managed ones."
        }
      ],
      decider: "<b>No long-term AWS credentials left in either workload</b>, plus <b>a private certificate authority</b> in the data center. One workload is on EC2, where a role arrives through an instance profile. The other is outside AWS and already has certificates, which is what IAM Roles Anywhere accepts.",
      takeaway: "Workloads use roles, not keys. On EC2 the role arrives through an instance profile. Outside AWS, IAM Roles Anywhere exchanges an X.509 certificate for temporary role credentials. IAM Roles Anywhere is a newer feature (July 2022), so older SAA-C03 study material rarely covers it.",
      refs: [
        { label: "IAM User Guide: Use an IAM role for applications on Amazon EC2 instances", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html" },
        { label: "IAM Roles Anywhere User Guide: What is IAM Roles Anywhere?", url: "https://docs.aws.amazon.com/rolesanywhere/latest/userguide/introduction.html" }
      ]
    },

    {
      id: "m01-q06",
      task: "1.1",
      topic: "Roles and STS",
      qualifier: "",
      stem: "<p>To save money, a company stops its development Amazon EC2 instances every evening. A solutions architect writes an AWS Lambda function that calls <code>ec2:StopInstances</code> for instances tagged <code>env=dev</code>, and an Amazon EventBridge rule that invokes the function at 20:00.</p>" +
        "<p>The rule invokes the function on time, but the function's log shows that the <code>StopInstances</code> call is not authorized. The solution must not use long-term credentials.</p>" +
        "<p>What should the solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Add a policy to the function's execution role that allows <code>ec2:StopInstances</code> on instances that are tagged <code>env=dev</code>.",
          correct: true,
          why: "A Lambda function runs as its execution role. Lambda assumes that role when the function is invoked and gives the code temporary credentials for it, so every AWS call the code makes is checked against that role's policies. The role is missing the EC2 permission. Adding it, limited to the tagged instances, fixes the call without storing any secret."
        },
        {
          text: "Add a statement that allows <code>ec2:StopInstances</code> to the function's resource-based policy, next to the statement for EventBridge.",
          correct: false,
          why: "The function's resource-based policy answers a different question: who may invoke or manage this function. It is the reason EventBridge can already call it. It describes access <i>to</i> the function and cannot give the function's code permission to call another service."
        },
        {
          text: "Give the EventBridge rule an IAM role that allows <code>ec2:StopInstances</code>, so that each invocation carries the permission with it.",
          correct: false,
          why: "Permissions do not travel with an invocation. Whoever triggers the function, the code inside it runs with the execution role's credentials and nothing else. A role on the caller's side controls only what the caller itself may do, such as invoking a target."
        },
        {
          text: "Create an IAM user that is allowed to stop the instances, and store its access keys in the function's environment variables.",
          correct: false,
          why: "The calls would succeed, but an access key is a long-term credential, which the requirement rules out. It is also unnecessary: the function already has an identity that receives temporary credentials, and that identity only needs the permission added."
        }
      ],
      decider: "<b>The rule invokes the function on time, but the StopInstances call is not authorized.</b> Invocation works, so the resource-based policy is fine. The failing call is made by the code, and the code runs as the execution role.",
      takeaway: "A Lambda function has two policies that face opposite ways. The execution role says what the function can do. The resource-based policy says who can invoke the function.",
      refs: [
        { label: "Lambda Developer Guide: Defining function permissions with an execution role", url: "https://docs.aws.amazon.com/lambda/latest/dg/lambda-intro-execution-role.html" },
        { label: "Lambda Developer Guide: Working with resource-based policies", url: "https://docs.aws.amazon.com/lambda/latest/dg/access-control-resource-based.html" }
      ]
    },

    {
      id: "m01-q07",
      task: "1.1",
      topic: "Roles and STS",
      qualifier: "least privilege",
      stem: "<p>At a payments company, developers deploy AWS Lambda functions in a shared account. Their policy allows <code>lambda:CreateFunction</code>, <code>lambda:UpdateFunctionConfiguration</code> and <code>iam:PassRole</code> on resource <code>*</code>.</p>" +
        "<p>The account also holds <code>ledger-admin-fn</code>, a highly privileged role that trusts the Lambda service and is used by the platform team's reconciliation function. A security review shows that any developer could run their own code with that role. Developers must still be able to deploy functions that use the <code>app-fn-*</code> roles.</p>" +
        "<p>What should a solutions architect do to close this gap and follow the principle of least privilege?</p>",
      select: 1,
      options: [
        {
          text: "Change the developers' <code>iam:PassRole</code> statement so that its resource lists only the ARNs of the <code>app-fn-*</code> roles.",
          correct: true,
          why: "When someone creates or reconfigures a function with a role, Lambda checks that the caller has <code>iam:PassRole</code> for that exact role. With resource <code>*</code>, a developer can hand any role that trusts Lambda to their own code, which is privilege escalation without ever touching the role directly. Listing only the <code>app-fn-*</code> roles takes <code>ledger-admin-fn</code> out of what they can pass and leaves normal deployments working. Adding the <code>iam:PassedToService</code> condition for <code>lambda.amazonaws.com</code> tightens it further."
        },
        {
          text: "Add a <code>Deny</code> for <code>sts:AssumeRole</code> on <code>ledger-admin-fn</code> to the developers' policy, so that they cannot use that role.",
          correct: false,
          why: "Developers never assume this role themselves. They pass it to Lambda, and the Lambda service assumes it when the function runs. The developer permission that matters at deployment time is <code>iam:PassRole</code>, so a Deny on <code>sts:AssumeRole</code> blocks a path nobody was using."
        },
        {
          text: "Tag <code>ledger-admin-fn</code> with <code>tier=admin</code>, and deny <code>iam:PassRole</code> when <code>aws:ResourceTag/tier</code> is <code>admin</code>.",
          correct: false,
          why: "Tag-based rules are a good pattern for many actions, but AWS documents that conditions on a role's tags do not give reliable results with <code>iam:PassRole</code>. It is also a block list: the next privileged role that someone forgets to tag is open again. Naming the roles that may be passed is both reliable and least privilege."
        },
        {
          text: "Remove <code>iam:PassRole</code> from the developers' policy completely, and keep the two Lambda actions exactly as they are.",
          correct: false,
          why: "This closes the gap by closing everything. A function cannot be created without an execution role, and handing over that role needs <code>iam:PassRole</code>. Developers could no longer deploy with the <code>app-fn-*</code> roles, which the scenario says they must."
        }
      ],
      decider: "<b>iam:PassRole on resource *</b>, and <b>must still be able to deploy functions that use the app-fn-* roles</b>. The permission is needed, so it has to be narrowed to the roles developers are meant to pass, not removed.",
      takeaway: "<code>iam:PassRole</code> decides which roles a person may hand to a service. With resource <code>*</code> plus the right to create compute, a person can run code as any role that trusts that service. Always scope it to named roles.",
      refs: [
        { label: "IAM User Guide: Grant a user permissions to pass a role to an AWS service", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_passrole.html" }
      ]
    },

    {
      id: "m01-q08",
      task: "1.1",
      topic: "Roles and STS",
      qualifier: "",
      stem: "<p>A nightly export job runs on an Amazon EC2 instance in a company's analytics account. The instance profile role <code>export-runner</code> calls <code>sts:AssumeRole</code> to obtain credentials for the role <code>warehouse-reader</code> in the data account, and then reads from the warehouse for about three hours.</p>" +
        "<p><code>warehouse-reader</code> has a maximum session duration of 12 hours. When the job requests a four-hour session, the <code>AssumeRole</code> call fails. When it requests no duration, the job fails after about one hour with an expired-token error. The job must keep using temporary credentials.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Request sessions of one hour or less, and have the job assume <code>warehouse-reader</code> again before each session expires.",
          correct: true,
          why: "The job uses one role's credentials to assume another role. That is role chaining, and a chained session is capped at one hour whatever the target role's maximum session duration says. Asking for more makes the call fail; asking for nothing gives the one-hour default. The cap cannot be raised, so a long job has to renew: call <code>AssumeRole</code> again before the credentials expire. The assume-role credential providers in the AWS SDKs can do this renewal for you."
        },
        {
          text: "Raise the maximum session duration of the <code>export-runner</code> role to 12 hours, so that the chained session can last as long.",
          correct: false,
          why: "The first role's setting is not what limits the second session. The one-hour cap comes from chaining itself and applies whatever either role is configured for. The setting also does not govern the credentials that EC2 delivers to an instance, because sessions that an AWS service assumes are outside it."
        },
        {
          text: "Have the job call <code>GetSessionToken</code> with a 12-hour duration first, and use those credentials to assume <code>warehouse-reader</code>.",
          correct: false,
          why: "<code>GetSessionToken</code> exists to give an IAM user temporary credentials, typically together with multi-factor authentication (MFA), and it must be called with that user's long-term credentials. Credentials that come from a role cannot call it. The job has only role credentials, so this path is closed."
        },
        {
          text: "Create an IAM user in the data account for the job, and keep its access keys in AWS Secrets Manager for the instance to read.",
          correct: false,
          why: "An access key never expires in the middle of a job, so the export would finish. But it is a long-term credential, and the requirement is to keep using temporary ones. This trades a renewal step for a standing secret in another account."
        }
      ],
      decider: "<b>The instance profile role calls sts:AssumeRole.</b> A role assuming a role is role chaining, which explains both symptoms: a request for more than one hour is refused, and the default lasts one hour.",
      takeaway: "Role chaining caps the session at one hour, regardless of the maximum session duration on either role. Long jobs must assume the role again before the credentials expire.",
      refs: [
        { label: "IAM User Guide: IAM roles (roles terms and concepts, role chaining)", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles.html" },
        { label: "IAM User Guide: Update the maximum session duration for a role", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_update-role-settings.html" }
      ]
    },

    /* ---------- Cross-account ---------- */

    {
      id: "m01-q09",
      task: "1.1",
      topic: "Cross-account",
      qualifier: "",
      stem: "<p>A film studio keeps finished episodes in the bucket <code>larkspur-masters</code> in its post-production account. A job in that account runs as the IAM role <code>publish-job</code>. It must copy selected episodes into the bucket <code>larkspur-outbound</code> in the studio's distribution account, using the S3 <code>CopyObject</code> API so that the files are copied inside S3 and never downloaded.</p>" +
        "<p>Company policy: no principal from outside the post-production account may read <code>larkspur-masters</code>. Today, <code>publish-job</code> can read that bucket and can do nothing else.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Add a bucket policy on <code>larkspur-outbound</code> that allows <code>s3:PutObject</code> to the <code>publish-job</code> role, and add the same permission to the role's identity-based policy.",
          correct: true,
          why: "<code>CopyObject</code> is a single request, and the one caller that makes it needs read access to the source and write access to the destination. With a resource-based policy on the destination bucket, <code>publish-job</code> stays itself: it keeps its read access in its own account and gains write access in the other. Because the accounts differ, both the bucket policy and the role's own policy must allow the write."
        },
        {
          text: "Create a role in the distribution account that can write to <code>larkspur-outbound</code> and trusts <code>publish-job</code>. Have the job assume it and then call <code>CopyObject</code>.",
          correct: false,
          why: "Assuming a role is a swap, not an addition. For as long as the job uses the assumed role's credentials, it has that role's permissions and none of its own. The copy request would arrive as a distribution-account principal, which cannot read <code>larkspur-masters</code> and, under the company policy, must never be allowed to."
        },
        {
          text: "Add <code>s3:PutObject</code> on <code>larkspur-outbound</code> to the identity-based policy of the <code>publish-job</code> role, and make no change in the distribution account.",
          correct: false,
          why: "An account can let its own principals <i>ask</i> for access to someone else's resource, but it cannot grant that access. Across accounts the resource owner has to allow it too. Without a bucket policy in the distribution account, the write is denied."
        },
        {
          text: "Create an IAM user in the distribution account that can write to <code>larkspur-outbound</code>, and have the job sign the copy request with that user's access keys.",
          correct: false,
          why: "This has the same flaw as assuming a role there: the request is made by a distribution-account identity, which has no read access to the source and is not allowed to get it. It also adds a long-term access key that the role-based design does not need."
        }
      ],
      decider: "<b>CopyObject</b> and <b>no principal from outside the post-production account may read</b> the source. One request needs both permissions at once, so the caller must keep its own identity. Only a resource-based policy lets it do that.",
      takeaway: "Assume a role and you give up your own permissions for that session. A resource-based policy lets a principal reach into another account while staying itself, which is what you need when one request touches both accounts.",
      refs: [
        { label: "IAM User Guide: Cross account resource access in IAM", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies-cross-account-resource-access.html" }
      ]
    },

    {
      id: "m01-q10",
      task: "1.1",
      topic: "Cross-account",
      qualifier: "most secure",
      stem: "<p>Courtside hires StatLine, a software as a service (SaaS) company that turns game events into shot charts. StatLine's service runs in StatLine's own AWS account and needs to read files from the bucket <code>courtside-game-events</code>. StatLine serves hundreds of leagues from that one account and gives each customer a unique customer identifier.</p>" +
        "<p>Courtside's security lead is concerned that another StatLine customer could trick StatLine's service into reading Courtside's files.</p>" +
        "<p>Which solution is the MOST secure way to give StatLine access?</p>",
      select: 1,
      options: [
        {
          text: "Create a read-only IAM role whose trust policy names StatLine's account and requires <code>sts:ExternalId</code> to equal Courtside's customer identifier.",
          correct: true,
          why: "StatLine's service acts for many customers with one identity, so the role has to check on whose behalf it is being assumed. StatLine passes each customer's identifier as the external ID when it assumes that customer's role. If another customer gives StatLine Courtside's role ARN, StatLine sends that other customer's identifier, the condition fails, and the role is not assumed. This is the confused deputy problem, and the external ID is the control built for it. A role also means StatLine only ever holds temporary credentials."
        },
        {
          text: "Create a read-only IAM role whose trust policy names StatLine's account as the trusted principal with no condition, and send StatLine the role ARN.",
          correct: false,
          why: "Temporary credentials and a narrowly scoped role are both right. What is missing is any check on <i>why</i> StatLine is assuming the role. Anyone who can get StatLine's service to use Courtside's role ARN, such as another customer who enters it in their own settings, gets Courtside's data. That is exactly the risk in the scenario."
        },
        {
          text: "Add a statement to the bucket policy that allows <code>s3:GetObject</code> to StatLine's AWS account, and give StatLine the bucket name.",
          correct: false,
          why: "A bucket policy can grant StatLine's account access, but it has nowhere to check an external ID, because that value exists only in a request to assume a role. StatLine's service could then read the bucket for any customer who names it, so the confused deputy risk is untouched."
        },
        {
          text: "Create an IAM user with read-only access to the bucket, and deliver its access keys to StatLine through StatLine's secure customer portal.",
          correct: false,
          why: "This hands a long-term secret to another company. It does not expire, Courtside cannot see how it is stored, and replacing it means coordinating a key change. Cross-account roles exist so that a third party never needs a standing credential from you."
        }
      ],
      decider: "<b>Serves hundreds of leagues from that one account</b>, and <b>another StatLine customer could trick StatLine's service</b>. A shared third-party identity that acts for many customers is the confused deputy setup, and the external ID is its fix.",
      takeaway: "For a third party that serves many customers from one account: a cross-account role with an <code>sts:ExternalId</code> condition in the trust policy. The external ID is not a secret; it ties each use of the role to one customer.",
      refs: [
        { label: "IAM User Guide: Access to AWS accounts owned by third parties", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_common-scenarios_third-party.html" },
        { label: "IAM User Guide: The confused deputy problem", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/confused-deputy.html" }
      ]
    },

    {
      id: "m01-q11",
      task: "1.1",
      topic: "Cross-account",
      qualifier: "",
      stem: "<p>A media company keeps its deployment pipeline in a tooling account. The pipeline runs as the IAM role <code>deployer</code> and must assume the role <code>release</code> in the production account to publish new versions. Both accounts belong to the same organization, and no service control policy (SCP) restricts AWS Security Token Service (AWS STS).</p>" +
        "<p>The <code>release</code> role exists and has the permissions it needs, but nothing in either account refers to the other account yet. The <code>AssumeRole</code> call fails with <code>AccessDenied</code>.</p>" +
        "<p>Which combination of changes makes the call succeed?</p>",
      select: 2,
      options: [
        {
          text: "In the production account, edit the trust policy of <code>release</code> to allow <code>sts:AssumeRole</code> for the <code>deployer</code> role in the tooling account.",
          correct: true,
          why: "A role's trust policy is its resource-based policy: it says who may assume the role. This is the production account, as owner of the role, agreeing to let the pipeline in. It is one of the two halves that a cross-account request needs."
        },
        {
          text: "In the tooling account, add a statement to the identity-based policy of <code>deployer</code> that allows <code>sts:AssumeRole</code> on the ARN of the <code>release</code> role.",
          correct: true,
          why: "This is the other half. The tooling account has to let its own principal make the request, because across accounts the caller's account and the resource's account are evaluated separately and both must say yes. Inside one account, a trust policy that names the caller would be enough; across two, it is not."
        },
        {
          text: "In the production account, attach a permissions policy to <code>release</code> that allows <code>sts:AssumeRole</code> for the <code>deployer</code> role in the tooling account.",
          correct: false,
          why: "A role's permissions policy describes what a session can do <i>after</i> the role has been assumed. It has no say in who may assume the role; only the trust policy does. The two are easy to mix up because both are attached to the same role."
        },
        {
          text: "In the tooling account, add a statement to the identity-based policy of <code>deployer</code> that allows <code>iam:PassRole</code> on the ARN of the <code>release</code> role.",
          correct: false,
          why: "<code>iam:PassRole</code> is the permission to hand a role to an AWS service, such as giving Lambda its execution role, and it works only inside one account. Taking on a role yourself is <code>sts:AssumeRole</code>. The pipeline is assuming, not passing."
        },
        {
          text: "In the management account, attach an SCP to both accounts that allows <code>sts:AssumeRole</code> between the tooling account and the production account.",
          correct: false,
          why: "An SCP only sets the outer limit of what principals in an account may use; it grants nothing. The scenario already says no SCP is in the way, so adding an Allow there changes nothing. The two missing Allows are in the accounts themselves."
        }
      ],
      decider: "<b>Nothing in either account refers to the other account yet.</b> A cross-account request needs an Allow from the resource's account (for a role, its trust policy) and an Allow from the caller's account (its identity-based policy).",
      takeaway: "Cross-account access always takes two Allows: the resource owner's resource-based policy, which for a role is the trust policy, and the caller's identity-based policy.",
      refs: [
        { label: "IAM User Guide: Cross-account policy evaluation logic", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic-cross-account.html" }
      ]
    },

    {
      id: "m01-q12",
      task: "1.1",
      topic: "Cross-account",
      qualifier: "least operational overhead",
      stem: "<p>Kestrel Robotics has 60 AWS accounts in one organization and adds several every month. Build artifacts are stored in an Amazon S3 bucket in the <code>shared-services</code> member account. The company has two requirements:</p>" +
        "<p>1. IAM principals in every account of the organization can read the artifacts, and nobody has to edit the bucket policy when an account is added.<br>2. No S3 bucket in any member account can be accessed by a principal from outside the organization, even if the bucket's owner writes a policy that allows it.</p>" +
        "<p>Which combination of actions meets these requirements with the LEAST operational overhead?</p>",
      select: 2,
      options: [
        {
          text: "In the artifacts bucket policy, allow <code>s3:GetObject</code> to principal <code>*</code> with the condition that <code>aws:PrincipalOrgID</code> equals the organization's ID.",
          correct: true,
          why: "<code>aws:PrincipalOrgID</code> matches any principal whose account belongs to the named organization, so one statement covers all 60 accounts and every account added later. That meets the first requirement. (The readers are in other accounts, so their own identity-based policies must also allow the read.) It does not meet the second requirement: an Allow with a condition decides who gets in through that statement, and does nothing about other statements or other buckets."
        },
        {
          text: "Attach a resource control policy (RCP) to the organization root that denies S3 actions unless <code>aws:PrincipalOrgID</code> equals the organization's ID.",
          correct: true,
          why: "An RCP is evaluated for requests <i>to resources</i> in member accounts, whoever the caller is and whichever account the caller comes from. An explicit Deny there cannot be overridden by any bucket policy, so a team that writes an over-generous policy still cannot let an outsider in. Attached at the root, it covers every member account, present and future. In practice the statement also exempts AWS services that act on your behalf, with <code>aws:PrincipalIsAWSService</code>."
        },
        {
          text: "Attach a service control policy (SCP) to the organization root that denies S3 actions unless <code>aws:PrincipalOrgID</code> equals the organization's ID.",
          correct: false,
          why: "This is the right statement in the wrong kind of policy. An SCP limits the principals in <i>your</i> accounts. A principal from outside the organization is not subject to your SCPs, so this policy never sees the request you are trying to stop. For your own principals the organization ID always matches, so the Deny never applies to anything."
        },
        {
          text: "In the artifacts bucket policy, list the account ID of every member account as a principal, and update the list from the account-creation process.",
          correct: false,
          why: "This grants the right access today, but the policy has to change every time an account joins or leaves, which is the upkeep the first requirement rules out. One condition on the organization ID does the same job with nothing to maintain."
        },
        {
          text: "Turn on S3 Block Public Access for every account in the organization, and prevent the member accounts from changing those account-level settings.",
          correct: false,
          why: "Block Public Access stops <i>public</i> access: bucket policies and access control lists (ACLs) that are open to anyone. A bucket policy that names one specific outside account is not public by that definition, so it keeps working. The second requirement is about every principal outside the organization, which is a much wider set than the public."
        }
      ],
      decider: "<b>Nobody has to edit the bucket policy when an account is added</b> points to <code>aws:PrincipalOrgID</code>. <b>Even if the bucket's owner writes a policy that allows it</b> points to a central Deny on the resources themselves, and because the callers to stop are outside the organization, that is an RCP and not an SCP.",
      takeaway: "Share inside the organization with <code>aws:PrincipalOrgID</code> in the resource-based policy. Fence the outside off with a resource control policy: SCPs limit your principals, RCPs limit access to your resources. RCPs are a newer feature (November 2024), added after the SAA-C03 exam guide was written.",
      refs: [
        { label: "AWS Organizations User Guide: Resource control policies (RCPs)", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_rcps.html" },
        { label: "IAM User Guide: AWS global condition context keys (aws:PrincipalOrgID)", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-keys.html" }
      ]
    },

    /* ---------- Organizations and SCPs ---------- */

    {
      id: "m01-q13",
      task: "1.1",
      topic: "Organizations and SCPs",
      qualifier: "",
      stem: "<p>A healthcare analytics company must keep all of its workloads in the Europe (Frankfurt) and Europe (Ireland) Regions. Its organization has 30 member accounts, and each account has its own administrators.</p>" +
        "<p>The compliance team requires that nobody in a member account, including those administrators, can create resources in any other Region. Global services such as IAM, Amazon Route 53 and Amazon CloudFront must keep working.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Attach a service control policy (SCP) to the organization root that denies requests to any other Region and exempts the global services.",
          correct: true,
          why: "The condition key <code>aws:RequestedRegion</code> holds the Region a request is sent to, so a Deny on every value except the two approved ones blocks work outside Frankfurt and Ireland. Putting it in an SCP at the root applies it to every principal in every member account, and account administrators cannot remove it. Global services such as IAM, Route 53 and CloudFront answer from a single endpoint in US East (N. Virginia), so their actions are listed under <code>NotAction</code> to keep them out of the Deny."
        },
        {
          text: "Attach an IAM policy that denies requests to any other Region to every user and role in each of the 30 member accounts.",
          correct: false,
          why: "The statement is right, but the place is wrong. Account administrators can detach an IAM policy or create a new role without it, so the restriction lasts only as long as they leave it alone. It also has to be kept in step across 30 accounts and every new principal."
        },
        {
          text: "Disable every Region except the two approved Regions in the account settings of each member account, and deny the action that enables a Region again.",
          correct: false,
          why: "Only opt-in Regions can be turned off. The Regions that are enabled by default, such as Asia Pacific (Tokyo) and Asia Pacific (Sydney), cannot be disabled in an account, so most of the map would stay open."
        },
        {
          text: "Deploy AWS Config rules in every Region that flag resources outside the two approved Regions and trigger a remediation action that deletes them.",
          correct: false,
          why: "AWS Config evaluates resources after they exist. It can report and even clean up, but for a time the resource is there, with data in a Region where it must never be. The requirement is that it cannot be created."
        }
      ],
      decider: "<b>Nobody in a member account, including those administrators, can create resources</b> in another Region. &quot;Cannot&quot; needs a preventive control, and &quot;including administrators&quot; needs one that lives above the account: an SCP.",
      takeaway: "Region lock for an organization: an SCP that denies on <code>aws:RequestedRegion</code>, with global services exempted through <code>NotAction</code>.",
      refs: [
        { label: "IAM User Guide: Example policy that denies access based on the requested Region", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_examples_aws_deny-requested-region.html" },
        { label: "AWS Account Management Reference: Enable or disable AWS Regions in your account", url: "https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-regions.html" }
      ]
    },

    {
      id: "m01-q14",
      task: "1.1",
      topic: "Organizations and SCPs",
      qualifier: "",
      stem: "<p>A retail company restricts its organization to two AWS Regions with a service control policy (SCP) attached to the organization root. The policy works as intended in every member account.</p>" +
        "<p>An audit finds a reporting server on Amazon EC2 in a third Region. An engineer launched it last month with an administrator role in the organization's management account. The company wants this workload to be governed by the same SCPs as everything else.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Move the workload to a member account, and use the management account only for the tasks that must be done there.",
          correct: true,
          why: "SCPs never apply to users or roles in the management account, wherever in the organization the policy is attached. The reason is that this account administers the organization, and a faulty SCP must not be able to lock it out. The consequence is that anything running there is outside your guardrails. AWS's guidance is to keep workloads out of the management account, and a member account is the only place where this server comes under the Region policy."
        },
        {
          text: "Attach the Region SCP directly to the management account, in addition to the attachment at the organization root.",
          correct: false,
          why: "The policy is already attached above the management account, at the root, and has no effect on it. Attaching it closer changes nothing, because the exemption comes from the account's role in the organization, not from where the policy sits."
        },
        {
          text: "Replace the <code>Deny</code> statement with an allow list at the root that permits actions in the two Regions only.",
          correct: false,
          why: "Allow list or deny list is a choice of style for member accounts. Neither style reaches the management account, so its administrator role would still be able to launch anywhere."
        },
        {
          text: "Attach a resource control policy (RCP) to the organization root that denies requests to resources outside the two Regions.",
          correct: false,
          why: "RCPs have the same blind spot: they do not apply to resources in the management account. They also cover only a specific list of services, and they are meant for limiting who can reach your resources, not where your own principals may build."
        }
      ],
      decider: "<b>In the organization's management account.</b> SCPs do not apply there, so no change to the policy can help; the workload has to move.",
      takeaway: "SCPs (and RCPs) do not restrict the management account. Keep workloads out of it, so that everything you run sits under your guardrails.",
      refs: [
        { label: "AWS Organizations User Guide: Best practices for the management account", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_best-practices_mgmt-acct.html" },
        { label: "AWS Organizations User Guide: Service control policies (SCPs)", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html" }
      ]
    },

    {
      id: "m01-q15",
      task: "1.1",
      topic: "Organizations and SCPs",
      qualifier: "",
      stem: "<p>A platform team wants developers in the <code>prototype</code> member account to use only Amazon DynamoDB, Amazon S3 and Amazon CloudWatch. It replaces <code>FullAWSAccess</code> on that account with a service control policy (SCP) that allows all actions in those three services.</p>" +
        "<p>The developers sign in with an IAM role whose only policy is <code>AmazonS3ReadOnlyAccess</code>. They report that they cannot create DynamoDB tables, and the team lead points out that the SCP allows DynamoDB.</p>" +
        "<p>What should a solutions architect do so that developers can create tables and the account stays restricted to the three services?</p>",
      select: 1,
      options: [
        {
          text: "Attach an identity-based policy that allows the required DynamoDB actions to the developers' role.",
          correct: true,
          why: "An Allow in an SCP does not give anyone a permission. It only leaves the action available to be granted inside the account. The developers' role has no policy that grants DynamoDB, so the request is denied by default. An identity-based policy on the role supplies the grant, and the SCP keeps the account inside the three services."
        },
        {
          text: "Attach <code>FullAWSAccess</code> to the account again, next to the SCP that allows the three approved services.",
          correct: false,
          why: "This widens the limit and still grants nothing: the role would be just as unable to create a table. It would also undo the restriction, because the SCPs attached at one level add up, and <code>FullAWSAccess</code> allows every service."
        },
        {
          text: "Attach a second SCP to the account that allows <code>dynamodb:*</code> when <code>aws:PrincipalArn</code> matches the developers' role.",
          correct: false,
          why: "Naming the role makes the SCP look like a grant, but it is still an SCP. DynamoDB was already inside the limit. What is missing is a policy in the account that gives the role the permission."
        },
        {
          text: "Set a permissions boundary on the developers' role that allows all DynamoDB, S3 and CloudWatch actions.",
          correct: false,
          why: "A permissions boundary is another limit, this time on one role instead of one account. Like an SCP, it grants nothing. The role would have two limits that both include DynamoDB and still no policy that grants it."
        }
      ],
      decider: "<b>Whose only policy is AmazonS3ReadOnlyAccess.</b> The SCP already permits DynamoDB, so the limit is not the problem. Nothing in the account grants it.",
      takeaway: "SCPs never grant. They mark out what may be granted; an identity-based or resource-based policy inside the account still has to do the granting.",
      refs: [
        { label: "AWS Organizations User Guide: Service control policies (SCPs)", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html" }
      ]
    },

    {
      id: "m01-q16",
      task: "1.1",
      topic: "Organizations and SCPs",
      qualifier: "",
      stem: "<p>An insurance company's organization is arranged as: root, then the <code>Workloads</code> organizational unit (OU), then the <code>Analytics</code> OU, then the account <code>analytics-prod</code>.</p>" +
        "<p>The root, the <code>Analytics</code> OU and the account each have the default <code>FullAWSAccess</code> policy. On the <code>Workloads</code> OU, an administrator detached <code>FullAWSAccess</code> and attached <code>CoreServicesOnly</code>, a service control policy (SCP) that allows only Amazon EC2, Amazon S3 and Amazon CloudWatch actions.</p>" +
        "<p>Analysts in <code>analytics-prod</code> use a role with <code>AmazonAthenaFullAccess</code>, but every Amazon Athena call is denied. The company wants them to be able to use Athena and the AWS Glue Data Catalog.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        {
          text: "Add the Athena and AWS Glue actions to the <code>CoreServicesOnly</code> policy that is attached to the <code>Workloads</code> OU.",
          correct: true,
          why: "For an action to be usable in an account, an SCP must allow it at every level on the path: the root, each OU, and the account. <code>Workloads</code> is on that path, and since <code>FullAWSAccess</code> was removed there, only EC2, S3 and CloudWatch get through. Athena is stopped at that level, so that level is where it has to be allowed."
        },
        {
          text: "Attach an SCP that allows the Athena and AWS Glue actions to the <code>Analytics</code> OU, which sits below <code>Workloads</code>.",
          correct: false,
          why: "The <code>Analytics</code> OU already allows everything through <code>FullAWSAccess</code>. A level lower down cannot give back what a level above has filtered out. There is no rule that the policy closest to the account wins."
        },
        {
          text: "Attach an SCP that allows the Athena and AWS Glue actions to the organization root, next to <code>FullAWSAccess</code>.",
          correct: false,
          why: "The root already allows every action. The request passes the root and is stopped one level down, at <code>Workloads</code>. Allowing it again at a level where it was never blocked changes nothing."
        },
        {
          text: "Attach <code>AdministratorAccess</code> to the analysts' role, so that it holds every Athena and AWS Glue permission.",
          correct: false,
          why: "The role already has the Athena permissions it needs. Identity-based policies work inside the limit set by the SCPs, and Athena is outside that limit for this account, so no policy on the role can make the calls succeed."
        }
      ],
      decider: "<b>On the Workloads OU, an administrator detached FullAWSAccess.</b> That OU is on the path to the account and no longer allows Athena, and an action must be allowed at every level of the path.",
      takeaway: "SCP Allows are checked at every level from the root to the account, and every level must allow the action. If you replace <code>FullAWSAccess</code> at one level, everything beneath it inherits the narrower limit.",
      refs: [
        { label: "AWS Organizations User Guide: SCP evaluation", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps_evaluation.html" }
      ]
    },

    /* ---------- Sign-in and federation ---------- */

    {
      id: "m01-q17",
      task: "1.1",
      topic: "Sign-in and federation",
      qualifier: "least operational overhead",
      stem: "<p>A fast-growing startup has outgrown its single AWS account. It plans to give each product team its own accounts and expects to create about 40 accounts over the next year.</p>" +
        "<p>The platform team of two wants every new account to be created from a pre-approved template, API activity and configuration history from all accounts to be collected in a dedicated logging account, and rules that prevent or detect drift from company policy.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Set up an AWS Control Tower landing zone, create accounts with Account Factory, and enable controls on the organizational units.",
          correct: true,
          why: "Control Tower is an orchestration layer over AWS Organizations, IAM Identity Center and other services. Its landing zone creates the multi-account baseline, including a log archive account and an audit account. Account Factory creates each new account from a template. Controls give you ready-made preventive rules (implemented as service control policies) and detective rules (implemented as AWS Config rules). All three requirements are features you switch on, not systems you build."
        },
        {
          text: "Create an organization in AWS Organizations, write service control policies by hand, and build account creation with scripts and AWS CloudFormation StackSets.",
          correct: false,
          why: "Every piece here is real, and together they can meet the requirements. But the two-person team would design, build and maintain the account pipeline, the logging setup and the policies themselves. That is the work Control Tower packages, so this is not the least overhead."
        },
        {
          text: "Enable AWS Config with an aggregator in each account, and deploy conformance packs that report the resources that break company policy.",
          correct: false,
          why: "AWS Config records and evaluates configuration, which covers the &quot;detect&quot; part only. It does not create accounts from a template, set up central logging of API activity, or prevent anything."
        },
        {
          text: "Enable IAM Identity Center, and create a permission set for each team that limits what its members can do in that team's accounts.",
          correct: false,
          why: "IAM Identity Center decides who can sign in to which account with which permissions. It is one ingredient of a multi-account setup, but it does not create accounts, collect logs or apply organization-wide rules."
        }
      ],
      decider: "<b>Created from a pre-approved template</b>, <b>a dedicated logging account</b>, <b>prevent or detect drift</b>, with the <b>least operational overhead</b>. That list is the feature list of Control Tower: Account Factory, the log archive account, and controls.",
      takeaway: "A governed multi-account environment with little to build: AWS Control Tower. It sits on top of AWS Organizations and adds the landing zone, Account Factory and controls.",
      refs: [
        { label: "AWS Control Tower User Guide: What is AWS Control Tower?", url: "https://docs.aws.amazon.com/controltower/latest/userguide/what-is-control-tower.html" }
      ]
    },

    {
      id: "m01-q18",
      task: "1.1",
      topic: "Sign-in and federation",
      qualifier: "least operational overhead",
      stem: "<p>A company has 40 AWS accounts in one organization and 300 engineers. The engineers already sign in to their other work tools through the company's identity provider (IdP), which supports Security Assertion Markup Language (SAML) 2.0 for sign-in and System for Cross-domain Identity Management (SCIM) for provisioning users and groups. In AWS, each engineer has a separate IAM user in every account they work in.</p>" +
        "<p>The company wants engineers to sign in once with their corporate credentials, to get different permissions in different accounts, and to lose all AWS access automatically when they are removed from the IdP.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Enable IAM Identity Center for the organization, connect the IdP with SAML and SCIM, and assign groups to accounts with permission sets.",
          correct: true,
          why: "IAM Identity Center is the single point of federation for an organization: you connect the IdP once, not once per account. SCIM keeps users and groups in step with the IdP, so removing someone there removes their access here. A permission set is a template of policies. When you assign it to a group for an account, Identity Center creates and maintains the matching role in that account. Engineers sign in to one portal and pick an account and a role."
        },
        {
          text: "Create a SAML identity provider and a set of federated IAM roles in each of the 40 accounts, and map the IdP groups to those roles.",
          correct: false,
          why: "Federating straight into IAM works. But the identity provider entry, the roles and their trust policies have to be created and kept up to date in every account separately. With 40 accounts, that is the overhead the question asks you to avoid."
        },
        {
          text: "Create an Amazon Cognito user pool that is federated with the IdP, and an identity pool that maps the signed-in users to IAM roles.",
          correct: false,
          why: "Cognito is built for the users of an application you write: it issues tokens to your app, and an identity pool can exchange them for AWS credentials. It has no access portal for AWS accounts and no permission sets, so you would be building workforce access to 40 accounts yourself."
        },
        {
          text: "Keep one IAM user per engineer in a central account, require multi-factor authentication, and let each user assume roles in the other accounts.",
          correct: false,
          why: "This cuts the number of IAM users, but each engineer still has a second identity and password that the IdP knows nothing about. When someone leaves, somebody has to remember to delete the IAM user. The requirement is corporate credentials and automatic removal."
        }
      ],
      decider: "<b>Sign in once with their corporate credentials</b> across <b>40 accounts</b>, with access removed <b>automatically</b>. Workforce single sign-on to many accounts with central assignment is IAM Identity Center.",
      takeaway: "Workforce access to many AWS accounts: IAM Identity Center, connected to the corporate IdP, with permission sets assigned per account. Federate once, not once per account.",
      refs: [
        { label: "IAM Identity Center User Guide: What is IAM Identity Center?", url: "https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html" },
        { label: "IAM Identity Center User Guide: Manage AWS accounts with permission sets", url: "https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html" }
      ]
    },

    {
      id: "m01-q19",
      task: "1.1",
      topic: "Sign-in and federation",
      qualifier: "most cost-effective",
      stem: "<p>A manufacturer runs Microsoft Active Directory (AD) in its own data center, connected to AWS by AWS Direct Connect. Its 500 employees must sign in to IAM Identity Center with their existing AD user names and passwords.</p>" +
        "<p>The on-premises AD must stay the only directory. The company does not want to run or pay for domain controllers in AWS, and password expiry and account lockout must still be enforced by the on-premises domain.</p>" +
        "<p>Which solution is the MOST cost-effective way to meet these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Create an AD Connector that points to the on-premises domain, and select it as the identity source for IAM Identity Center.",
          correct: true,
          why: "AD Connector is a proxy, not a directory. It forwards sign-in requests to the domain controllers you already run, so the on-premises AD stays the single source of users and its password and lockout policies apply unchanged. There is no second domain to administer. IAM Identity Center accepts an AD Connector as its identity source, which is all this scenario needs."
        },
        {
          text: "Create an AWS Managed Microsoft AD directory with a trust to the on-premises domain, and select that directory as the identity source.",
          correct: false,
          why: "This works technically: Identity Center can use AWS Managed Microsoft AD, and a trust lets on-premises users sign in. But it is a real Active Directory running on domain controllers in AWS, which is a second directory to pay for and manage. It is the right choice when workloads in AWS need Active Directory itself, and that is not the case here."
        },
        {
          text: "Create a Simple AD directory in AWS, recreate the 500 users in it, and select that directory as the identity source.",
          correct: false,
          why: "Simple AD is a standalone directory with its own users. It does not support trust relationships, so it cannot use the on-premises accounts, and employees would get a second set of credentials. IAM Identity Center also does not accept Simple AD as a connected directory."
        },
        {
          text: "Add domain controllers for the on-premises domain on Amazon EC2 instances, and point an AD Connector at those instances.",
          correct: false,
          why: "Extending the domain into AWS is a legitimate pattern when applications in AWS need a domain controller close by. Here it means running, patching and paying for exactly the servers the company said it does not want, to do what a connector to the existing ones already does."
        }
      ],
      decider: "<b>The on-premises AD must stay the only directory</b>, and the company <b>does not want to run or pay for domain controllers in AWS</b>. Sign-in only, with no new directory, is the description of AD Connector.",
      takeaway: "AD Connector is a proxy to the directory you already have. AWS Managed Microsoft AD is a real Active Directory in AWS. Choose the connector when existing users only need to sign in; choose the managed directory when workloads in AWS need Active Directory.",
      refs: [
        { label: "AWS Directory Service Administration Guide: AD Connector", url: "https://docs.aws.amazon.com/directoryservice/latest/admin-guide/directory_ad_connector.html" },
        { label: "IAM Identity Center User Guide: Microsoft AD directory as an identity source", url: "https://docs.aws.amazon.com/singlesignon/latest/userguide/manage-your-identity-source-ad.html" }
      ]
    },

    {
      id: "m01-q20",
      task: "1.2",
      topic: "Sign-in and federation",
      qualifier: "least operational overhead",
      stem: "<p>Courtside is launching a mobile app for fans. Fans sign up with an email address or with their Google or Apple account, and the app calls an Amazon API Gateway API that must accept requests only from signed-in fans. The league expects several hundred thousand fans.</p>" +
        "<p>Separately, 25 league office staff need console and command-line access to Courtside's six AWS accounts, with different permissions in each account.</p>" +
        "<p>Which combination of actions meets these requirements with the LEAST operational overhead?</p>",
      select: 2,
      options: [
        {
          text: "Create an Amazon Cognito user pool with Google and Apple as identity providers, and use the user pool as the authorizer for the API.",
          correct: true,
          why: "A user pool is a user directory for an application. It handles sign-up, sign-in and social identity providers, and issues tokens to the app. API Gateway can validate those tokens itself with a Cognito authorizer, so only signed-in fans get through. It is designed for a customer base of this size, and none of the fans becomes an identity in your AWS accounts."
        },
        {
          text: "Enable IAM Identity Center, add the staff as users in groups, and assign the groups to the six accounts with permission sets.",
          correct: true,
          why: "Staff are a workforce: a small, known group that needs to work <i>inside</i> AWS accounts. IAM Identity Center gives them one sign-in for the console and the command line, and permission sets let the same person have different rights in different accounts. This is the second half of the answer, because the two populations need two different services."
        },
        {
          text: "Add each fan as a user in IAM Identity Center at sign-up, and assign the fans a permission set that allows them to call the API.",
          correct: false,
          why: "IAM Identity Center is for workforce users: people you add yourself or bring in from your company's identity source. It is not a sign-up service for the public. A permission set also becomes an IAM role in your AWS accounts, so this would give hundreds of thousands of customers a way into the accounts themselves."
        },
        {
          text: "Create an IAM user for each fan at sign-up, and have the mobile app sign its API requests with that fan's own access keys.",
          correct: false,
          why: "IAM users are identities inside your AWS account, meant for a limited number of people or workloads. Creating one per customer would put long-term access keys on every phone, and IAM offers no sign-up flow, password reset or social sign-in to build on."
        },
        {
          text: "Create an Amazon Cognito identity pool for the staff, and map each staff member to an administrator role in each of the six accounts.",
          correct: false,
          why: "An identity pool exchanges a token for temporary AWS credentials so that an application can call AWS services for its user. It is not a sign-in to the AWS console, and it has no notion of assigning people to several accounts. You would be writing your own access portal."
        }
      ],
      decider: "Two populations: <b>fans sign up</b> to use <b>a mobile app</b>, and <b>staff need console and command-line access</b> to AWS accounts. Application customers go to Amazon Cognito; workforce access to AWS accounts goes to IAM Identity Center.",
      takeaway: "Ask who is signing in, and to what. Customers of your application: Amazon Cognito user pools. Your workforce, into AWS accounts: IAM Identity Center.",
      refs: [
        { label: "Amazon Cognito Developer Guide: What is Amazon Cognito?", url: "https://docs.aws.amazon.com/cognito/latest/developerguide/what-is-amazon-cognito.html" },
        { label: "IAM Identity Center User Guide: What is IAM Identity Center?", url: "https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html" }
      ]
    },

    /* ---------- ABAC and delegation ---------- */

    {
      id: "m01-q21",
      task: "1.1",
      topic: "ABAC and delegation",
      qualifier: "least operational overhead",
      stem: "<p>Courtside stores playbooks in the bucket <code>courtside-playbook-vault</code>, with one prefix per team: <code>falcons/</code>, <code>comets/</code>, <code>tide/</code> and <code>pioneers/</code>. Coaches sign in through the league's SAML 2.0 identity provider (IdP), which can include each coach's team id in the sign-in assertion.</p>" +
        "<p>Today every team has its own IAM role and its own policy that names the team's prefix. The league is growing to 30 teams, and the platform team wants to stop writing a policy for each new team. A coach must be able to read and write only under their own team's prefix.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Have the IdP pass the team id as a session tag, and use one role whose policy allows the prefix <code>${aws:PrincipalTag/team}/*</code>.",
          correct: true,
          why: "This is attribute-based access control (ABAC). The policy does not name a team; it contains a variable that AWS fills in, for each request, with the <code>team</code> tag on the caller's session. A Falcons coach's session resolves the resource to <code>falcons/*</code>, and a Tide coach's to <code>tide/*</code>. Team 30 needs a prefix and a value in the IdP, and no IAM change at all. For the tag to arrive, the role's trust policy must also allow <code>sts:TagSession</code>."
        },
        {
          text: "Create one IAM group per team with a policy for that team's prefix, and add each coach to the group that belongs to their team.",
          correct: false,
          why: "This is still one policy per team, moved from roles to groups, so team 30 still means writing policy 30. Groups also hold IAM users only. Coaches who sign in through an IdP are federated sessions, not IAM users, and cannot be put in a group."
        },
        {
          text: "Create one S3 access point per team with an access point policy limited to that team's prefix, and direct coaches to their team's access point.",
          correct: false,
          why: "Access points do divide up access to a shared bucket, but each one is a resource with its own policy. Thirty teams would mean thirty access points and thirty policies: the same growth, in a different place."
        },
        {
          text: "Add a <code>team</code> tag to the bucket, and allow access when <code>aws:ResourceTag/team</code> equals the coach's <code>aws:PrincipalTag/team</code> value.",
          correct: false,
          why: "Matching a principal tag to a resource tag is the classic ABAC pattern, and it works when each team has its own resource. Here all teams share one bucket, and a tag on the bucket describes the whole bucket with a single value. It cannot tell <code>falcons/</code> from <code>tide/</code>."
        }
      ],
      decider: "<b>Stop writing a policy for each new team</b>, and the IdP <b>can include each coach's team id</b>. An attribute on the principal plus a policy variable gives one policy that fits every team.",
      takeaway: "When policies differ by one value only, tag the principal with that value and write one policy that uses <code>${aws:PrincipalTag/…}</code>. A new team then needs a tag, not a policy.",
      refs: [
        { label: "IAM User Guide: IAM policy elements: Variables and tags", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_variables.html" },
        { label: "IAM User Guide: Pass session tags in AWS STS", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_session-tags.html" }
      ]
    },

    {
      id: "m01-q22",
      task: "1.1",
      topic: "ABAC and delegation",
      qualifier: "",
      stem: "<p>Courtside's junior developers build AWS Lambda functions and need an execution role for each one. Today they wait several days for the platform team to create each role. The platform team wants developers to create the roles themselves.</p>" +
        "<p>The security requirement is strict: no role created by a developer may ever be able to use anything beyond Amazon S3, Amazon DynamoDB and Amazon CloudWatch Logs, even if the developer attaches <code>AdministratorAccess</code> to it.</p>" +
        "<p>Which combination of steps meets these requirements?</p>",
      select: 2,
      options: [
        {
          text: "Create a customer managed policy, <code>DevBoundary</code>, that allows only S3, DynamoDB and CloudWatch Logs actions, to be used as a permissions boundary.",
          correct: true,
          why: "A permissions boundary is a managed policy used as a ceiling. A role that carries it can use only what its own policies allow <i>and</i> the boundary allows, so <code>AdministratorAccess</code> on such a role is worth exactly the three services. This step defines the ceiling. On its own it does nothing, because nothing yet makes developers put it on the roles they create."
        },
        {
          text: "Allow developers to create roles and attach policies only when the request sets <code>DevBoundary</code> as the boundary, using the <code>iam:PermissionsBoundary</code> condition key.",
          correct: true,
          why: "This is the half that makes the ceiling unavoidable. With the condition on <code>iam:CreateRole</code>, <code>iam:AttachRolePolicy</code> and <code>iam:PutRolePolicy</code>, a developer's request succeeds only for a role that has <code>DevBoundary</code> on it. They can attach whatever they like, and the boundary caps it. To finish the job, developers must also be denied removing the boundary and editing the boundary policy."
        },
        {
          text: "Set a permissions boundary on the developers' own role that caps what they can do, and allow them <code>iam:CreateRole</code> without any condition.",
          correct: false,
          why: "A boundary limits the identity it is set on, not the identities that identity creates. The developers would be capped, but a role they create would start with no boundary. They could give it <code>AdministratorAccess</code> and pass it to a Lambda function, and their code would run with full access."
        },
        {
          text: "Attach a service control policy (SCP) to the account that denies <code>iam:CreateRole</code> and <code>iam:AttachRolePolicy</code> for the developers' role.",
          correct: false,
          why: "This certainly stops a developer from creating an over-privileged role, because it stops them from creating any role. The first requirement is that developers create the roles themselves. An SCP could be part of a design that <i>requires</i> the boundary, but a flat Deny on role creation is not that."
        },
        {
          text: "Give developers the AWS managed policy <code>IAMFullAccess</code>, and review the roles they create every week with IAM Access Analyzer.",
          correct: false,
          why: "A weekly review finds a problem after it exists. For up to a week an over-privileged role could be used, and with <code>IAMFullAccess</code> a developer could grant themselves anything in the meantime. The requirement says <i>may ever</i>, which calls for a control that prevents, not one that reports."
        }
      ],
      decider: "<b>Create the roles themselves</b>, and <b>may ever … even if the developer attaches AdministratorAccess</b>. Delegating role creation safely needs a ceiling on the created roles (a permissions boundary) and a rule that makes the ceiling mandatory (the <code>iam:PermissionsBoundary</code> condition).",
      takeaway: "To let people create roles safely: define a permissions boundary, then allow role creation only when that boundary is attached. The boundary on the <i>created</i> role is what protects you, not a boundary on the creator.",
      refs: [
        { label: "IAM User Guide: Permissions boundaries for IAM entities (delegating responsibility)", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html" }
      ]
    },

    /* ---------- Account hygiene ---------- */

    {
      id: "m01-q23",
      task: "1.1",
      topic: "Account hygiene",
      qualifier: "most secure",
      stem: "<p>Juniper Analytics is a three-person startup with a single AWS account. A security review finds that the founders share the root user's password and use it for daily administration, and that a deployment script runs with a root user access key.</p>" +
        "<p>Which combination of actions is the MOST secure way to fix this?</p>",
      select: 2,
      options: [
        {
          text: "Delete the root user's access key, turn on multi-factor authentication (MFA) for the root user, and keep it for the few tasks that require it.",
          correct: true,
          why: "The root user can do anything in the account and cannot be restricted by IAM policies, so the goal is to make it hard to misuse and rarely used. An access key for it is a permanent, unrestricted credential sitting in a script, and AWS's guidance is not to have one. MFA protects the sign-in that remains for the short list of tasks only the root user can do."
        },
        {
          text: "Create a user for each founder in IAM Identity Center with an administrator permission set, and run the deployment script with an IAM role.",
          correct: true,
          why: "Locking the root user away works only if there is something better to use. Individual identities tie each action to a person, let you reduce permissions later, and let you remove one founder's access without affecting the others. Identity Center and roles both hand out temporary credentials, so nothing permanent replaces the root key."
        },
        {
          text: "Attach a least-privilege IAM policy to the root user, so that daily administration no longer runs with full access to the account.",
          correct: false,
          why: "You cannot attach an identity-based policy or a permissions boundary to the root user. Its access inside its own account is always complete, which is the reason not to use it day to day."
        },
        {
          text: "Rotate the root user's access key every 90 days, and store the current key in AWS Secrets Manager for the deployment script to read.",
          correct: false,
          why: "Rotation shortens the life of one key but keeps the real problem: a credential with unlimited permissions that a script can read. The right number of root access keys is zero, and the script should have its own role with only the permissions it needs."
        },
        {
          text: "Create an organization from this account, and attach a service control policy (SCP) to the account that denies actions by the root user.",
          correct: false,
          why: "SCPs can restrict the root user of a <i>member</i> account. An account that creates an organization becomes its management account, and SCPs have no effect there. The shared password and the access key would also still exist."
        }
      ],
      decider: "<b>Share the root user's password</b>, <b>daily administration</b>, and <b>a root user access key</b>. Two faults need two fixes: protect the root user itself, and give people and scripts their own identities so that nobody needs it.",
      takeaway: "Root user: no access keys, MFA on, used only for the tasks that require it. Daily work runs through individual identities with temporary credentials.",
      refs: [
        { label: "IAM User Guide: Root user best practices for your AWS account", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html" },
        { label: "IAM User Guide: AWS account root user (tasks that require root user credentials)", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_root-user.html" }
      ]
    },

    {
      id: "m01-q24",
      task: "1.1",
      topic: "Account hygiene",
      qualifier: "least operational overhead",
      stem: "<p>A fintech company has 35 AWS accounts in one organization. After a contractor's outside account was found in an AWS Key Management Service (AWS KMS) key policy, the security team wants an always-current list of every S3 bucket, IAM role, KMS key and AWS Secrets Manager secret that can be accessed from outside the organization.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Create an IAM Access Analyzer external access analyzer with the organization as its zone of trust, and review its findings.",
          correct: true,
          why: "Access Analyzer reads the resource-based policies on supported resources, which include buckets, role trust policies, KMS keys and secrets, and works out who they let in. With the organization as the zone of trust, access from inside the organization is treated as expected, and every grant to a principal outside it becomes a finding. It analyzes again when a policy changes, so the list stays current with nothing to build. Analyzers are Regional, so you create one in each Region you use."
        },
        {
          text: "Generate the IAM credential report in each of the 35 accounts every day, and combine the reports in a central account.",
          correct: false,
          why: "The credential report lists the IAM users in one account and the state of their credentials: passwords, access keys, and multi-factor authentication (MFA) devices. It is the tool for finding old keys and users without MFA. It contains nothing about resource policies or who they let in."
        },
        {
          text: "Enable the AWS Config managed rules that detect publicly readable and publicly writable S3 buckets in every account.",
          correct: false,
          why: "These rules cover one resource type and one kind of exposure: buckets open to the public. A key policy that names one specific outside account is not public, and roles, keys and secrets are not buckets. The incident that prompted the request would not have been found."
        },
        {
          text: "Query the AWS CloudTrail logs from all 35 accounts for requests whose calling account does not belong to the organization.",
          correct: false,
          why: "CloudTrail shows access that has already happened. A grant that nobody has used yet leaves no trace, and it is exactly what the team wants to find before it is used. The team would also have to build and maintain the queries."
        }
      ],
      decider: "<b>Can be accessed from outside the organization</b>, across several resource types, and <b>always-current</b>. That is a question about what policies allow, which is what the external access findings of IAM Access Analyzer answer.",
      takeaway: "Who outside can reach our resources? IAM Access Analyzer, external access, with the organization as the zone of trust. Which users have old keys or no MFA? The IAM credential report.",
      refs: [
        { label: "IAM User Guide: Using IAM Access Analyzer", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/what-is-access-analyzer.html" },
        { label: "IAM User Guide: Generate credential reports for your AWS account", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_credentials_getting-report.html" }
      ]
    }
  ]
};
