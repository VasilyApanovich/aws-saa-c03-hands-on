# 09 Data protection: visuals review

## Verified
- Diagrams read as PNG: concepts-1 (envelope encryption), concepts-2 (cross-account two doors), concepts-3 (edge/network layers), concepts-4 (detection services), lab-1 (lab architecture). concepts-1, concepts-2 and lab-1 had no overlap, clipping or wrong arrows and are technically right.
- tools/render_diagrams.py only matches `<figure class="diagram">` exactly, so it skipped all four concepts.html figures (`class="diagram dp-fig"`). They were rendered with a temp copy of the script using a relaxed regex (/private/tmp/claude-501/dp/render.py); the tool itself was not edited.
- concepts.html text read in full: KMS key types, key policy/grants, 4 KB Encrypt limit, rotation, multi-Region keys, imported material, S3/EBS/RDS encryption and snapshot sharing, CloudHSM vs KMS (FIPS note already correct), ACM regional rules, Secrets Manager vs Parameter Store, WAF attach points, Shield tiers, Firewall Manager, Network Firewall, GuardDuty/Inspector/Macie/Security Hub/Detective, CloudTrail, Config, Object Lock / Vault Lock, newer features.
- Widget (finding-to-service matcher) traced: all correct -> 8 of 8, green; item 6 answered GuardDuty -> red, "Answer: Config. ..."; item 4 left blank -> red, "Answer: Security Hub. ..."; Reset clears classes, text and saved state. Answers and explanations match the page table. `node --check` passes.
- Final checks on concepts.html: ends with `</html>`, no hex colours, no duplicate ids.

## Changed (all in site/modules/09-data-protection/concepts.html)
- Edge diagram (#edge figure): VPC zone widened to x=305..740, height 130, so the ALB sits inside the VPC (an ALB lives in VPC subnets). Caption changed from "Shield and WAF act before traffic reaches your VPC" to "at the edge and at the load balancer, before traffic reaches your instances". Re-rendered: clean.
- Detection diagram (#detection figure): GuardDuty -> Detective connector rerouted over the top and down the right side (`M430 58H745V278H726`); before, it crossed the Inspector and Macie arrows and looked like Inspector fed Detective. Re-rendered: clean.
- S3 options cell (#kms-services table): SSE-S3 default noted as "since January 2023", with a note that older exam questions may treat encryption as opt-in.
- SSE-C exam trap: added that since April 2026 S3 disables SSE-C by default on new buckets (and existing buckets in accounts that never used it); exam assumes it works. Source: AWS What's New, 2026/04 s3-default-bucket-security-setting.
- Secrets Manager rotation cell and the 30-day check-yourself answer: "managed rotation" was used for the RDS/Aurora/Redshift/DocumentDB rotation templates. Corrected: those use AWS-provided Lambda rotation templates; managed rotation (no Lambda) is when RDS manages the master password.

## Needs human review
- tools/render_diagrams.py regex misses `class="diagram ..."` figures with extra classes (line 36); other modules may have unrendered diagrams too.
- Edge diagram puts Network Firewall between ALB and instances. Valid, but the more common pattern inspects at the IGW before the ALB; consider a note.
- ACM and WAF attach lists name App Runner, which is now closed to new customers (concepts.html #acm and WAF paragraph in #edge). Not changed.
- Inspector "uses the Systems Manager agent on EC2": agentless EC2 scanning also exists now; not changed.
- Widget item 6 (port 22 open, non-compliant) could also surface as a Security Hub control finding; Config is the intended answer and is defensible.
- Widget not traced: restoring a saved state from SAA.store (depends on assets/app.js API, not read).
