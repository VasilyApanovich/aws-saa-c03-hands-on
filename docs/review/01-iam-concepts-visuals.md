# Review: 01-iam concepts.html (diagrams, text, widget)

## Verified
- Rendered and inspected all 7 `figure.diagram` SVGs (request flow, role vs session, ARN parts, evaluation gates, union/intersection/both, cross-account patterns A/B, ABAC). No overlaps, clipping or misdirected arrows; each matches its caption.
- AssumeRole stepper SVG (not a `figure.diagram`, so the tool skips it) rendered separately with all highlights on: legible, arrows correct.
- Text checked: request context, principals table, AKIA/ASIA, policy elements, Principal forms, ARN parts, condition operators and global keys (SourceIp/VPC endpoint, MultiFactorAuthPresent absent for long-term keys, PrincipalArn = role ARN), policy variables, managed vs inline (5 versions), six policy types, evaluation order (deny, RCP, SCP, resource, identity, boundary, session), same-account "twist" table (user/role/session ARN), session durations (900 s min, 1 h default, 12 h max, chaining 1 h), service-linked roles, PassRole, external ID, ABAC/session tags.
- Doc lookups: RCP supported-service list (now several dozen, launched with S3/STS/KMS/SQS/Secrets Manager); RCPs do not affect service-linked roles or management-account resources. Both match the page.
- Widget `evaluate()` traced by hand and executed with node for: bucket policy names role with silent identity (Allowed), boundary silent (implicit deny by boundary), cross-account with only bucket policy (implicit deny, caller side missing), IAM user named directly with silent boundary (Allowed, boundary bypassed), role named with silent session policy (implicit deny by session policy), resource explicit deny (explicit). All agree with the page text and AWS evaluation logic.
- `node --check` on the extracted script: OK. File ends with `</html>`, no duplicate ids, no hex colours (only `#abac` anchors).

## Changed
- site/modules/01-iam/concepts.html, stepper step 3 panel: "three secrets and a deadline" -> "three credential values and a deadline" (the access key ID is not a secret).

## Needs human review
- Diagram 5 (union): the second circle is drawn over the first, which hides part of the first circle's outline. It reads correctly, but you may want to style it.
- concepts.html, PassRole paragraph: the "eight IAM actions" list of direct escalation actions is a reasonable selection, not a complete list (for example SetDefaultPolicyVersion and the permissions-boundary delete actions are left out). Not changed.
- tools/render_diagrams.py does not capture the stepper SVG (`.iam-stepper`). I checked it by hand. Future reviews need to do the same.
