/* Module 6 question bank: Storage.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m06"] = {
  title: "Storage",
  questions: [

    /* ---------- Storage classes and lifecycle ---------- */

    {
      id: "m06-q01",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "most cost-effective",
      stem: "<p>Courtside stores scouting clips in Amazon S3. Some clips are watched daily for a week and then forgotten; others sit untouched for months and suddenly get hundreds of views when a player is traded. Nobody can predict which clip will be popular, and the team does not want to write or tune rules for it. Retrieval must stay in milliseconds.</p>" +
        "<p>Which storage class is the most cost-effective choice?</p>",
      select: 1,
      options: [
        { text: "S3 Intelligent-Tiering, so S3 moves each object between access tiers based on its own access history.", correct: true,
          why: "Intelligent-Tiering is built for unknown or changing access patterns. It watches each object and moves it to a cheaper tier after a period without access, then back to the frequent tier when it is read, with no retrieval fee. You pay a small per-object monitoring charge instead of guessing." },
        { text: "S3 Standard-IA for every clip, with a lifecycle rule that moves clips back to S3 Standard when they are read.", correct: false,
          why: "Lifecycle rules cannot move objects back to a warmer class, and Standard-IA charges a per-GB retrieval fee, which hurts badly when a clip suddenly gets hundreds of views." },
        { text: "S3 Standard with a lifecycle rule that moves every clip to S3 Glacier Instant Retrieval after 30 days.", correct: false,
          why: "Age is the wrong signal here: a 200-day-old clip can become the hottest object in the bucket, and Glacier Instant Retrieval has high per-GB retrieval charges. The stem also says nobody wants to write rules." },
        { text: "S3 One Zone-IA, because the clips can be re-downloaded from the league's video provider if a zone is lost.", correct: false,
          why: "Nothing in the stem says the clips are re-creatable, and One Zone-IA still charges retrieval fees and assumes infrequent access. It fixes the wrong problem." }
      ],
      decider: "<b>Nobody can predict which clip will be popular</b> and <b>does not want to write or tune rules</b>. Unknown, shifting access with millisecond reads is exactly what Intelligent-Tiering is for.",
      takeaway: "Unknown or changing access patterns: S3 Intelligent-Tiering. Known patterns by age: lifecycle rules.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m06-q02",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "most cost-effective",
      stem: "<p>Courtside generates thumbnail images from game film. The originals stay in S3 Standard in another bucket. The thumbnails are read a few times a month, must load in milliseconds, and can be regenerated from the originals in an hour if they are ever lost.</p>" +
        "<p>Which storage class is the most cost-effective for the thumbnails?</p>",
      select: 1,
      options: [
        { text: "S3 One Zone-IA", correct: true,
          why: "The data is infrequently accessed, needs millisecond reads, and is re-creatable. One Zone-IA is about 20% cheaper than Standard-IA because it keeps data in a single Availability Zone. Losing that zone costs an hour of regeneration, which the stem says is acceptable." },
        { text: "S3 Standard-IA", correct: false,
          why: "Standard-IA would work, but you pay for multi-AZ resilience the data does not need. The re-creatable data is the constraint that flips the answer to One Zone-IA." },
        { text: "S3 Glacier Flexible Retrieval", correct: false,
          why: "Retrieval takes minutes to hours, so thumbnails could not load in milliseconds." },
        { text: "S3 Express One Zone", correct: false,
          why: "Express One Zone is a high-performance class for latency-sensitive, heavily accessed data at a higher storage price. It is not a low-cost class for rarely read objects." }
      ],
      decider: "<b>Can be regenerated from the originals</b>. Re-creatable, infrequently accessed data with millisecond reads points to One Zone-IA.",
      takeaway: "One Zone-IA is for infrequently accessed data you can afford to lose: copies, thumbnails, secondary backups.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m06-q03",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "most cost-effective",
      stem: "<p>The league must keep every referee report for ten years. Reports are opened about once a quarter, during disciplinary reviews, and when a review starts the panel needs the report on screen immediately.</p>" +
        "<p>Which storage class meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "S3 Glacier Instant Retrieval", correct: true,
          why: "Glacier Instant Retrieval is for long-lived data accessed about once a quarter that still needs millisecond retrieval. Storage is cheaper than Standard-IA; retrieval costs more, which is fine at quarterly access." },
        { text: "S3 Glacier Flexible Retrieval with Expedited retrievals", correct: false,
          why: "Expedited retrieval usually takes minutes, not milliseconds, and costs extra per request. It fails the \"immediately\" requirement." },
        { text: "S3 Glacier Deep Archive", correct: false,
          why: "Deep Archive is the cheapest class, but retrieval takes hours. It suits data you almost never read and can wait for." },
        { text: "S3 Standard-IA", correct: false,
          why: "Standard-IA gives millisecond access, but its storage price is higher than Glacier Instant Retrieval. For data read about once a quarter, Glacier Instant Retrieval is the cheaper fit." }
      ],
      decider: "<b>Once a quarter</b> plus <b>immediately</b>. Rare access with millisecond retrieval is Glacier Instant Retrieval.",
      takeaway: "Glacier Instant Retrieval: archive pricing, millisecond reads, about quarterly access, 90-day minimum.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m06-q04",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "lowest cost",
      stem: "<p>Courtside must keep raw broadcast feeds from past seasons for seven years for a rights agreement. The feeds are almost never read. If a broadcaster requests one, the contract gives Courtside two business days to deliver it.</p>" +
        "<p>Which storage class meets these requirements at the lowest cost?</p>",
      select: 1,
      options: [
        { text: "S3 Glacier Deep Archive", correct: true,
          why: "Deep Archive has the lowest storage price in S3. Standard retrieval completes within 12 hours and bulk within 48 hours, both inside the two-business-day window. The 180-day minimum is no issue for seven-year data." },
        { text: "S3 Glacier Flexible Retrieval", correct: false,
          why: "It meets the retrieval window too, but it costs more to store than Deep Archive. Paying for faster retrieval you do not need is not lowest cost." },
        { text: "S3 Glacier Instant Retrieval", correct: false,
          why: "Millisecond retrieval is not required here, and its storage price is well above Deep Archive." },
        { text: "S3 Intelligent-Tiering with the archive tiers turned off", correct: false,
          why: "Without the opt-in archive tiers, Intelligent-Tiering bottoms out at an instant-access tier, which costs far more than Deep Archive for data that is never read." }
      ],
      decider: "<b>Almost never read</b> and <b>two business days</b> to deliver. A retrieval window measured in days allows the cheapest class.",
      takeaway: "If the business can wait hours to days, Glacier Deep Archive is the cheapest place to keep data in S3.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m06-q05",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's ticketing service writes large debug log files (several MB each) to S3 Standard. Engineers read them in the first few days when chasing a bug, and a lifecycle rule already deletes them 20 days after creation. A FinOps review proposes adding a rule that moves the logs to S3 Standard-IA after 5 days to save money.</p>" +
        "<p>What should a solutions architect recommend?</p>",
      select: 1,
      options: [
        { text: "Keep the logs in S3 Standard and keep the 20-day expiration rule.", correct: true,
          why: "Standard-IA bills at least 30 days of storage per object. A log that lives 15 days in Standard-IA is charged as if it stayed 30, which costs more than leaving it in Standard. Lifecycle also does not move objects to Standard-IA before they are 30 days old, so the proposed rule cannot even be created as written." },
        { text: "Add the proposed rule that moves the logs to S3 Standard-IA after 5 days.", correct: false,
          why: "Lifecycle transitions to Standard-IA require objects to be at least 30 days old, and the 30-day minimum storage charge would erase any saving for objects deleted at day 20." },
        { text: "Move the logs to S3 One Zone-IA after 5 days, because logs are re-creatable.", correct: false,
          why: "One Zone-IA has the same 30-day minimum duration and the same 30-day transition rule as Standard-IA, so it has the same problem." },
        { text: "Move the logs to S3 Glacier Instant Retrieval after 5 days.", correct: false,
          why: "Glacier Instant Retrieval has a 90-day minimum storage charge, which makes short-lived objects even more expensive." }
      ],
      decider: "<b>Deletes them 20 days after creation</b>. Short-lived objects never reach the minimum storage durations of the colder classes, so tiering them costs more.",
      takeaway: "Check minimum durations before tiering: Standard-IA and One Zone-IA 30 days, Glacier Instant and Flexible 90, Deep Archive 180.",
      refs: [{ label: "S3 User Guide: Transitioning objects using lifecycle", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-transition-general-considerations.html" }]
    },

    {
      id: "m06-q06",
      task: "4.1",
      topic: "Storage classes",
      qualifier: "least operational overhead",
      stem: "<p>The <code>courtside-film</code> bucket has versioning turned on. Editors overwrite highlight reels many times a day, and the bucket bill has tripled even though the size of the current objects is flat. Storage Lens also shows many gigabytes of incomplete multipart uploads from a flaky upload tool. Old versions must be kept for 14 days in case an edit needs to be undone.</p>" +
        "<p>Which combination of actions reduces the cost with the least operational overhead?</p>",
      select: 2,
      options: [
        { text: "Add a lifecycle rule that permanently deletes noncurrent versions 14 days after they become noncurrent.", correct: true,
          why: "Every overwrite in a versioned bucket keeps the previous version, and you pay for it. A <code>NoncurrentVersionExpiration</code> action removes old versions after the 14-day undo window, automatically." },
        { text: "Add a lifecycle rule that aborts incomplete multipart uploads a few days after they start.", correct: true,
          why: "Parts of an upload that never completed are stored and billed but never show up as objects. The abort-incomplete-multipart-upload lifecycle action cleans them up without anyone writing a script." },
        { text: "Suspend versioning on the bucket.", correct: false,
          why: "Suspending versioning stops new versions from being created, but keeps every version that already exists and removes the 14-day undo window the team needs." },
        { text: "Turn on MFA delete for the bucket.", correct: false,
          why: "MFA delete protects versions from being deleted; it saves no money and makes cleanup harder." },
        { text: "Move the bucket's current objects to S3 Intelligent-Tiering.", correct: false,
          why: "The cost comes from noncurrent versions and orphaned upload parts, not from the current objects, whose size is flat." }
      ],
      decider: "<b>Size of the current objects is flat</b> and <b>incomplete multipart uploads</b>. The bill is in old versions and orphaned parts, and lifecycle rules clean up both.",
      takeaway: "In a versioned bucket, pair versioning with noncurrent-version expiration, and always add an abort-incomplete-multipart-upload rule.",
      refs: [{ label: "S3 User Guide: Managing the lifecycle of objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html" }]
    },

    /* ---------- Data protection ---------- */

    {
      id: "m06-q07",
      task: "1.3",
      topic: "Data protection",
      qualifier: "",
      stem: "<p>A coach ran a cleanup script that issued a <code>DeleteObject</code> request, without a version ID, for the file <code>playbooks/2026/zone-defense.pdf</code> in a bucket that has versioning turned on. The file no longer appears in listings.</p>" +
        "<p>How can the file be restored most quickly?</p>",
      select: 1,
      options: [
        { text: "Delete the delete marker that is now the current version of the object.", correct: true,
          why: "A delete without a version ID in a versioned bucket does not remove data. S3 adds a delete marker as the new current version, which hides the object. Removing the delete marker makes the previous version current again." },
        { text: "Restore the bucket from its most recent AWS Backup recovery point.", correct: false,
          why: "That would work only if a backup plan exists, and it is far slower and broader than needed. The old version is still in the bucket." },
        { text: "Copy the object back from the destination bucket of cross-Region replication.", correct: false,
          why: "No replication is mentioned, and the object was never actually deleted. Versioning alone is enough to undo this." },
        { text: "Open a support case to recover the object, since deleted S3 objects are kept for 30 days.", correct: false,
          why: "S3 has no hidden recycle bin. Without versioning, a delete is permanent; with versioning, you recover it yourself." }
      ],
      decider: "<b>Without a version ID</b> in a bucket that <b>has versioning turned on</b>. That request creates a delete marker, it does not destroy data.",
      takeaway: "In a versioned bucket a plain delete adds a delete marker; delete the marker to undo it. Only a delete with a version ID is permanent.",
      refs: [{ label: "S3 User Guide: Using versioning", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html" }]
    },

    {
      id: "m06-q08",
      task: "1.3",
      topic: "Data protection",
      qualifier: "",
      stem: "<p>Courtside added a cross-Region replication rule from <code>courtside-film</code> in us-west-2 to a bucket in us-east-1. Both buckets have versioning turned on. A week later, the disaster-recovery test finds two problems: film uploaded before the rule was created is missing from the destination, and files that editors deleted (without version IDs) in the source still appear in the destination.</p>" +
        "<p>Which combination of actions fixes these problems?</p>",
      select: 2,
      options: [
        { text: "Run an S3 Batch Replication job to replicate the objects that existed before the rule was created.", correct: true,
          why: "Replication rules apply only to objects written after the rule exists. Batch Replication is the supported way to copy existing objects (and retry failed ones) under the same rule." },
        { text: "Turn on delete marker replication in the replication rule.", correct: true,
          why: "By default, delete markers created by a delete without a version ID are not replicated. Turning on delete marker replication makes those deletes show up in the destination too." },
        { text: "Turn on S3 Replication Time Control for the rule.", correct: false,
          why: "Replication Time Control gives an SLA for how fast new objects replicate. It does nothing for old objects or for delete markers." },
        { text: "Turn on versioning in the destination bucket.", correct: false,
          why: "The stem says both buckets already have versioning, which replication requires anyway. That is not the gap." },
        { text: "Replace the rule with a same-Region replication rule.", correct: false,
          why: "SRR and CRR follow the same rules about existing objects and delete markers, and a same-Region copy does not meet the disaster-recovery goal." }
      ],
      decider: "<b>Uploaded before the rule was created</b> and <b>deleted without version IDs</b>. Those are the two things replication skips by default.",
      takeaway: "Replication is not retroactive (use Batch Replication), skips delete markers unless you opt in, and never replicates deletes of specific versions.",
      refs: [{ label: "S3 User Guide: Replicating objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication.html" }]
    },

    {
      id: "m06-q09",
      task: "1.3",
      topic: "Data protection",
      qualifier: "",
      stem: "<p>Signed player contracts are stored as PDFs in S3. A regulator requires that no one, including administrators and the AWS account root user, can overwrite or delete a contract for seven years after it is signed.</p>" +
        "<p>Which solution meets this requirement?</p>",
      select: 1,
      options: [
        { text: "Turn on S3 Object Lock and apply a seven-year retention period in compliance mode.", correct: true,
          why: "In compliance mode, no user, including the root user, can delete a locked object version or shorten its retention until the period ends. That is exactly the regulator's wording." },
        { text: "Turn on S3 Object Lock and apply a seven-year retention period in governance mode.", correct: false,
          why: "Governance mode can be bypassed by anyone with the <code>s3:BypassGovernanceRetention</code> permission, which an administrator can grant. It fails \"no one, including administrators\"." },
        { text: "Turn on versioning and MFA delete, and keep the root user's MFA device in a safe.", correct: false,
          why: "MFA delete adds friction, but the root user can still delete versions with the MFA device. It is not an immutability guarantee." },
        { text: "Add a bucket policy that denies <code>s3:DeleteObject</code> to all principals.", correct: false,
          why: "Anyone who can edit the bucket policy, including the root user, can remove that statement and then delete." }
      ],
      decider: "<b>No one, including administrators and the root user</b>. Only Object Lock compliance mode cannot be overridden by anybody.",
      takeaway: "Object Lock compliance mode: nobody can delete until retention ends. Governance mode: privileged users can bypass.",
      refs: [{ label: "S3 User Guide: Locking objects with Object Lock", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html" }]
    },

    {
      id: "m06-q10",
      task: "1.3",
      topic: "Data protection",
      qualifier: "",
      stem: "<p>The league's lawyers are in a dispute with a sponsor. They need dozens of marketing assets in an Object Lock-enabled bucket to be protected from deletion until the case is closed. Nobody knows how long the case will take, so the lawyers do not want to set any end date, and they want to release the protection themselves the day it ends.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Place a legal hold on each object version, and remove it when the case closes.", correct: true,
          why: "A legal hold has no expiry date: it protects an object version until someone with <code>s3:PutObjectLegalHold</code> removes it. That fits an open-ended case that ends on a day nobody can predict." },
        { text: "Apply a compliance-mode retention period of ten years to be safe.", correct: false,
          why: "Compliance retention cannot be shortened, so the lawyers could not release the assets when the case ends. They would be stuck for ten years." },
        { text: "Apply a governance-mode retention period of one year and extend it each year.", correct: false,
          why: "Any retention period, even in governance mode, sets a retain-until date, which the lawyers want to avoid. Users with <code>s3:BypassGovernanceRetention</code> could release it early, but that is an override plus yearly upkeep, not the tool built for an open-ended hold." },
        { text: "Copy the assets to S3 Glacier Deep Archive until the case is closed.", correct: false,
          why: "A storage class controls cost and retrieval speed, not deletion. Archived objects can still be deleted." }
      ],
      decider: "<b>Nobody knows how long</b> and <b>release the protection themselves</b>. An open-ended hold you switch off is a legal hold, not a retention period.",
      takeaway: "Retention period: fixed date. Legal hold: no date, stays until removed.",
      refs: [{ label: "S3 User Guide: Locking objects with Object Lock", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html" }]
    },

    {
      id: "m06-q11",
      task: "1.3",
      topic: "Data protection",
      qualifier: "most secure",
      stem: "<p>Courtside uses AWS Backup to protect its EBS volumes, EFS file systems and RDS databases in a production account in AWS Organizations. After a ransomware incident at another league, the security team wants backups that an attacker with administrator access to the production account cannot delete, and wants a copy that survives even if that account is lost entirely.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Apply AWS Backup Vault Lock in compliance mode to the backup vault.", correct: true,
          why: "Vault Lock in compliance mode is WORM for the vault: once the grace period ends, nobody, including the root user, can delete recovery points early or change the lock." },
        { text: "Add a copy rule to the backup plan that copies recovery points to a vault in a separate backup account in the organization.", correct: true,
          why: "Cross-account copy puts a second copy outside the production account's blast radius. Compromising or losing the production account does not touch it." },
        { text: "Encrypt the backups with a customer managed KMS key in the production account.", correct: false,
          why: "Encryption protects confidentiality. An administrator in that account can still delete recovery points, and might even schedule the key for deletion." },
        { text: "Replace AWS Backup with Amazon Data Lifecycle Manager policies for EBS snapshots.", correct: false,
          why: "Data Lifecycle Manager covers only EBS snapshots and AMIs, and the snapshots live in the same account the attacker controls." },
        { text: "Turn on S3 versioning for the bucket that AWS Backup uses.", correct: false,
          why: "AWS Backup stores recovery points in backup vaults, not in a bucket you manage, so there is no such bucket to version." }
      ],
      decider: "<b>With administrator access to the production account cannot delete</b> plus <b>survives even if that account is lost</b>. One needs immutability (Vault Lock), the other needs a copy elsewhere (cross-account).",
      takeaway: "Ransomware-proof backups: AWS Backup Vault Lock for immutability, cross-account (and often cross-Region) copies for isolation.",
      refs: [
        { label: "AWS Backup Developer Guide: Vault Lock", url: "https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html" },
        { label: "AWS Backup Developer Guide: What is AWS Backup", url: "https://docs.aws.amazon.com/aws-backup/latest/devguide/whatisbackup.html" }
      ]
    },

    /* ---------- Security and access ---------- */

    {
      id: "m06-q12",
      task: "1.3",
      topic: "Security and access",
      qualifier: "",
      stem: "<p>Medical records for players are stored in S3. The compliance team requires encryption at rest, a log of every use of the encryption key that shows who decrypted which object, and the ability to stop a team from reading the data by revoking its permission on the key, separately from S3 permissions. AWS must manage key storage.</p>" +
        "<p>Which encryption option meets these requirements?</p>",
      select: 1,
      options: [
        { text: "SSE-KMS with a customer managed key", correct: true,
          why: "With SSE-KMS every encrypt and decrypt is a KMS API call recorded in CloudTrail. A customer managed key has its own key policy, so access to the key is a second permission layer you can revoke independently of the bucket policy." },
        { text: "SSE-S3", correct: false,
          why: "SSE-S3 encrypts at rest with keys S3 manages entirely. There is no per-use key log and no separate key permission to revoke." },
        { text: "SSE-C", correct: false,
          why: "With SSE-C the customer supplies and stores the key on every request. That violates \"AWS must manage key storage\", and there is no KMS key policy to revoke." },
        { text: "Client-side encryption with keys stored on the application servers", correct: false,
          why: "The application holds the keys, so AWS does not manage them and there is no CloudTrail record of each key use." }
      ],
      decider: "<b>Log of every use of the encryption key</b> and <b>revoking its permission on the key</b>. Both are features of KMS keys, and you can only control a key policy on a customer managed key.",
      takeaway: "Need key-use audit or separation of duties: SSE-KMS with a customer managed key. Just encryption at rest: SSE-S3. You hold the key: SSE-C.",
      refs: [{ label: "S3 User Guide: Server-side encryption", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/serv-side-encryption.html" }]
    },

    {
      id: "m06-q13",
      task: "4.1",
      topic: "Security and access",
      qualifier: "most cost-effective",
      stem: "<p>A stats pipeline reads and writes millions of small objects per hour in a bucket that uses SSE-KMS with a customer managed key. The AWS KMS line on the bill is now larger than the S3 storage line, and the pipeline occasionally sees KMS throttling errors. The security team insists on keeping SSE-KMS with the same key.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Turn on S3 Bucket Keys for the bucket.", correct: true,
          why: "A bucket key is a short-lived key S3 derives from the KMS key and uses for many objects, so S3 calls KMS far less often. That cuts KMS request costs sharply and reduces throttling, while objects stay SSE-KMS under the same key." },
        { text: "Switch the bucket's default encryption to SSE-S3.", correct: false,
          why: "That would remove the KMS cost, but it breaks the requirement to keep SSE-KMS with the same key." },
        { text: "Request a higher KMS request-rate quota and accept the cost.", correct: false,
          why: "A quota increase may stop throttling, but it does nothing about the cost, which the question asks to reduce." },
        { text: "Use a separate customer managed key for each prefix to spread the load.", correct: false,
          why: "KMS request quotas are shared per account and Region, not per key, and you still pay for every request. More keys add management work without reducing calls." }
      ],
      decider: "<b>Larger than the S3 storage line</b> plus <b>keeping SSE-KMS with the same key</b>. Fewer KMS calls without changing the encryption type is what bucket keys do.",
      takeaway: "High-volume SSE-KMS buckets: turn on S3 Bucket Keys to cut KMS requests and cost.",
      refs: [{ label: "S3 User Guide: Reducing the cost of SSE-KMS with S3 Bucket Keys", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucket-key.html" }]
    },

    {
      id: "m06-q14",
      task: "1.3",
      topic: "Security and access",
      qualifier: "most secure",
      stem: "<p>A scout from a partner club, who has no AWS account, needs to download one private game-film file from Courtside's bucket. Access must end after 24 hours. The bucket has S3 Block Public Access turned on at the account level, and that setting must not change.</p>" +
        "<p>Which solution is the most secure?</p>",
      select: 1,
      options: [
        { text: "Generate a presigned URL for the object that expires in 24 hours, signed with credentials that can read the object, and send it to the scout.", correct: true,
          why: "A presigned URL carries the signer's permission for one object and one operation, and stops working at its expiry. The bucket stays private and Block Public Access is untouched. To last the full 24 hours it must be signed with credentials that live that long (an IAM user access key allows up to 7 days); a URL signed with temporary role credentials stops working when that session ends." },
        { text: "Add a bucket policy statement that allows <code>s3:GetObject</code> on the object to principal <code>*</code> for 24 hours.", correct: false,
          why: "That is a public policy, which Block Public Access rejects. Even without it, the object would be open to anyone who finds the URL." },
        { text: "Create an IAM user for the scout with a policy that allows reading the object, and delete it after 24 hours.", correct: false,
          why: "This creates long-lived credentials for an outsider and depends on someone remembering to delete them. More risk and more work than a URL that expires on its own." },
        { text: "Set the object ACL to <code>public-read</code> and reset it after 24 hours.", correct: false,
          why: "Block Public Access ignores or blocks public ACLs, and with the default Object Ownership setting ACLs are turned off entirely." }
      ],
      decider: "<b>No AWS account</b>, <b>one file</b>, <b>end after 24 hours</b>. Temporary, object-level access for an outsider is a presigned URL.",
      takeaway: "Share a private object temporarily with anyone: presigned URL. Its access is limited by the signer's permissions and by the URL's expiry.",
      refs: [{ label: "S3 User Guide: Sharing objects with presigned URLs", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/ShareObjectPreSignedURL.html" }]
    },

    {
      id: "m06-q15",
      task: "1.3",
      topic: "Security and access",
      qualifier: "most secure",
      stem: "<p>Courtside wants to publish its box-score website, a set of static HTML, CSS and JavaScript files, from an S3 bucket. The site must be served over HTTPS on <code>scores.courtside.example</code>, and the bucket must stay private with Block Public Access turned on.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Create an Amazon CloudFront distribution with the bucket's REST endpoint as the origin, using origin access control (OAC), and an ACM certificate for the domain.", correct: true,
          why: "CloudFront serves HTTPS on a custom domain and signs its requests to the bucket with OAC, so the bucket never has to be public." },
        { text: "Add a bucket policy that allows <code>s3:GetObject</code> to the <code>cloudfront.amazonaws.com</code> service principal, with a condition on the distribution's ARN.", correct: true,
          why: "This is the other half of OAC: the bucket trusts only that one distribution. The policy is not public, so Block Public Access stays on." },
        { text: "Turn on S3 static website hosting and point the domain at the website endpoint.", correct: false,
          why: "The S3 website endpoint supports only HTTP and requires public read access to the objects, so it fails both requirements." },
        { text: "Turn off Block Public Access on the bucket and allow public reads in the bucket policy.", correct: false,
          why: "This directly breaks \"the bucket must stay private\", and still does not give HTTPS on a custom domain." },
        { text: "Generate presigned URLs for each page and embed them in the HTML.", correct: false,
          why: "Presigned URLs expire, so the site would break, and they still would not put HTTPS on the custom domain." }
      ],
      decider: "<b>Served over HTTPS on scores.courtside.example</b> plus <b>bucket must stay private</b>. The S3 website endpoint can do neither; CloudFront with OAC does both.",
      takeaway: "Private bucket plus public HTTPS site: CloudFront with origin access control, and a bucket policy that trusts only that distribution.",
      refs: [
        { label: "CloudFront Developer Guide: Restricting access to an S3 origin", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html" },
        { label: "S3 User Guide: Hosting a static website", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/WebsiteHosting.html" }
      ]
    },

    {
      id: "m06-q16",
      task: "3.1",
      topic: "Hybrid and transfer",
      qualifier: "",
      stem: "<p>Camera crews at arenas in Europe and Asia upload 4 GB game-film files to a bucket in us-west-2 over the public internet. Uploads are slow, and when a connection drops the whole file has to be sent again.</p>" +
        "<p>Which combination of actions will improve upload performance and reliability?</p>",
      select: 2,
      options: [
        { text: "Turn on S3 Transfer Acceleration for the bucket and upload through the accelerate endpoint.", correct: true,
          why: "Transfer Acceleration routes uploads to the nearest CloudFront edge location and carries them over the AWS backbone, which helps most for large files sent over long distances." },
        { text: "Use multipart upload so the file is sent in parts that upload in parallel and can be retried one by one.", correct: true,
          why: "Multipart upload sends parts in parallel for throughput, and a failed part is retried alone instead of the whole 4 GB file. AWS recommends it for objects over about 100 MB." },
        { text: "Turn on Requester Pays for the bucket.", correct: false,
          why: "Requester Pays changes who pays for requests and downloads. It has no effect on speed." },
        { text: "Set up cross-Region replication to buckets in Europe and Asia.", correct: false,
          why: "Replication copies objects after they have been uploaded; it does not make the upload itself faster." },
        { text: "Store the files in S3 One Zone-IA to reduce write latency.", correct: false,
          why: "Storage classes affect cost and resilience, not how fast data travels from another continent." }
      ],
      decider: "<b>Europe and Asia</b> and <b>the whole file has to be sent again</b>. Distance is solved by Transfer Acceleration; restarts are solved by multipart upload.",
      takeaway: "Large uploads from far away: Transfer Acceleration for the distance, multipart upload for throughput and retries.",
      refs: [
        { label: "S3 User Guide: Transfer Acceleration", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/transfer-acceleration.html" },
        { label: "S3 User Guide: Multipart upload", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html" }
      ]
    },

    /* ---------- File and block storage ---------- */

    {
      id: "m06-q17",
      task: "3.1",
      topic: "File and block storage",
      qualifier: "least operational overhead",
      stem: "<p>A content-management application runs on Linux EC2 instances in an Auto Scaling group across three Availability Zones. Every instance must read and write the same set of uploaded images through a POSIX file system, and storage must grow and shrink with no capacity planning.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Amazon EFS, mounted on every instance over NFS", correct: true,
          why: "EFS is a managed NFS file system that many Linux instances in different AZs can mount at the same time. It grows and shrinks automatically, and with the Regional type it stores data across multiple AZs." },
        { text: "An Amazon EBS volume with Multi-Attach turned on", correct: false,
          why: "EBS is AZ-scoped, so instances in other AZs cannot attach it. Multi-Attach also needs a cluster-aware file system, and you size the volume yourself." },
        { text: "Amazon FSx for Windows File Server", correct: false,
          why: "It is an SMB file system built for Windows workloads, and you choose its capacity. Linux NFS clients are the wrong fit." },
        { text: "An NFS server on an EC2 instance with a large gp3 volume", correct: false,
          why: "It is a single point of failure in one AZ, and you patch, size and scale it yourself: the opposite of least overhead." }
      ],
      decider: "<b>Linux</b>, <b>across three Availability Zones</b>, <b>POSIX file system</b> shared by every instance, <b>no capacity planning</b>. That is EFS's description.",
      takeaway: "Shared Linux file system across AZs with elastic size: Amazon EFS. EBS is one AZ and, normally, one instance.",
      refs: [{ label: "Amazon EFS User Guide: What is Amazon EFS", url: "https://docs.aws.amazon.com/efs/latest/ug/whatisefs.html" }]
    },

    {
      id: "m06-q18",
      task: "3.1",
      topic: "File and block storage",
      qualifier: "least operational overhead",
      stem: "<p>The league's accounting team runs a Windows application that keeps shared files on an on-premises Windows file server. The files are accessed over SMB, and permissions use NTFS ACLs tied to the company's Microsoft Active Directory. The team is moving the application to EC2 Windows instances and wants a managed replacement for the file server.</p>" +
        "<p>Which service meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Amazon FSx for Windows File Server joined to the Active Directory", correct: true,
          why: "FSx for Windows File Server is a managed native Windows file system: SMB, NTFS ACLs, Active Directory integration, and Multi-AZ deployments, with no servers to patch." },
        { text: "Amazon EFS", correct: false,
          why: "EFS is NFS for Linux clients. It does not speak SMB to Windows or understand NTFS ACLs." },
        { text: "Amazon FSx for Lustre", correct: false,
          why: "Lustre is a high-performance file system for Linux compute clusters, not a Windows SMB share." },
        { text: "Amazon S3 with S3 File Gateway on an EC2 instance", correct: false,
          why: "File Gateway is for giving on-premises clients file access to S3. In AWS it adds a gateway to run and maps files to objects, which is not a like-for-like Windows file server." }
      ],
      decider: "<b>SMB</b>, <b>NTFS ACLs</b> and <b>Active Directory</b>. Those are Windows file server features, which point to FSx for Windows File Server.",
      takeaway: "Windows, SMB and AD: FSx for Windows File Server. Linux and NFS: EFS. Need NFS, SMB and iSCSI together or NetApp features: FSx for NetApp ONTAP.",
      refs: [{ label: "FSx for Windows File Server User Guide: What is FSx for Windows File Server", url: "https://docs.aws.amazon.com/fsx/latest/WindowsGuide/what-is.html" }]
    },

    {
      id: "m06-q19",
      task: "3.1",
      topic: "File and block storage",
      qualifier: "",
      stem: "<p>Courtside's analytics team runs a nightly machine-learning job on hundreds of Linux EC2 instances. The training data, several hundred terabytes of player-tracking files, lives in an S3 bucket. The job needs sub-millisecond latency and hundreds of GB/s of aggregate throughput, and the results must end up back in S3.</p>" +
        "<p>Which storage solution should the team use for the job?</p>",
      select: 1,
      options: [
        { text: "Amazon FSx for Lustre linked to the S3 bucket through a data repository association", correct: true,
          why: "Lustre is a parallel file system built for HPC and ML throughput. Linked to S3, it presents the bucket's objects as files, loads them as they are read, and can export results back to the bucket." },
        { text: "Amazon EFS with Elastic throughput", correct: false,
          why: "EFS is a good general shared file system, but it is not built for this level of parallel HPC throughput, and on the 2022 exam it has no built-in link to an S3 bucket. (In April 2026 AWS launched S3 Files, built on EFS, which mounts a bucket as a file system; FSx for Lustre remains the exam answer for HPC over S3 data.)" },
        { text: "Mount the bucket on each instance with Mountpoint for Amazon S3", correct: false,
          why: "Mountpoint gives high read throughput for large sequential reads, but it is not a POSIX file system with sub-millisecond latency for a tightly coupled job." },
        { text: "Amazon FSx for Windows File Server", correct: false,
          why: "It is an SMB file system for Windows workloads, not a parallel file system for Linux compute clusters." }
      ],
      decider: "<b>Hundreds of Linux instances</b>, <b>sub-millisecond latency</b>, <b>lives in an S3 bucket</b>. HPC throughput with an S3 link is FSx for Lustre.",
      takeaway: "HPC or ML scratch storage over data in S3: FSx for Lustre linked to the bucket.",
      refs: [{ label: "FSx for Lustre User Guide: What is FSx for Lustre", url: "https://docs.aws.amazon.com/fsx/latest/LustreGuide/what-is.html" }]
    },

    /* ---------- Hybrid and transfer ---------- */

    {
      id: "m06-q20",
      task: "3.1",
      topic: "Hybrid and transfer",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's headquarters has 60 TB of historic game film on an on-premises NFS server and a dedicated 10 Gbps AWS Direct Connect link with plenty of spare capacity. The film must be moved to Amazon S3 within two weeks. After the move, video editors in the office will keep opening recent film through an NFS share with local-network speed for frequently used files, while the data lives in S3.</p>" +
        "<p>Which combination of services meets these requirements with the least operational overhead?</p>",
      select: 2,
      options: [
        { text: "AWS DataSync to copy the 60 TB from the NFS server to S3", correct: true,
          why: "DataSync is the managed online migration service: an agent reads the NFS share and transfers in parallel over the network with encryption and integrity checks. Even at half the link's speed, 60 TB takes about a day or two." },
        { text: "Amazon S3 File Gateway in the office, presenting the bucket as an NFS share with a local cache", correct: true,
          why: "S3 File Gateway gives on-premises clients an NFS or SMB share whose files are stored as S3 objects, and caches recently used data locally for low-latency access." },
        { text: "AWS Snowball Edge devices to ship the 60 TB", correct: false,
          why: "Offline transfer makes sense when the network is too slow. A spare 10 Gbps link moves the data well inside two weeks, without shipping and handling devices. (Also, Snowball Edge has been closed to new customers since November 2025; the 2022 exam still treats it as the offline option.)" },
        { text: "AWS Transfer Family with an SFTP endpoint", correct: false,
          why: "Transfer Family gives partners SFTP, FTPS or FTP access to S3. It is not an NFS share and is not a bulk migration tool." },
        { text: "Volume Gateway in stored mode", correct: false,
          why: "Volume Gateway presents iSCSI block volumes backed up to AWS as EBS snapshots. Editors need an NFS file share whose files are S3 objects." }
      ],
      decider: "<b>Plenty of spare capacity</b> on a 10 Gbps link rules out offline transfer, and <b>NFS share ... while the data lives in S3</b> is the definition of S3 File Gateway.",
      takeaway: "One-time or scheduled online transfer: DataSync. Ongoing on-premises file access to S3 with a local cache: S3 File Gateway. Not enough bandwidth: Snowball on the exam (closed to new customers today).",
      refs: [
        { label: "DataSync User Guide: What is AWS DataSync", url: "https://docs.aws.amazon.com/datasync/latest/userguide/what-is-datasync.html" },
        { label: "Amazon S3 File Gateway User Guide", url: "https://docs.aws.amazon.com/filegateway/latest/files3/what-is-file-s3.html" }
      ]
    }

  ]
};
