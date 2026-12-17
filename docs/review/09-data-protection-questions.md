# Module 9 (Data protection) – question review

## Verified
- Read all 20 questions in `site/modules/09-data-protection/quiz-data.js`. For each one I checked that the key is the single best answer (or the best two), that each "why" is accurate, and that the decider phrase actually appears in the stem.
- `python3 tools/check_refs.py 09-data-protection`: 24 links, 0 problems, so no reference changes were needed.
- Three facts checked in the AWS docs:
  - ACM exportable public certificates exist since 2025. They are paid, export must be chosen when the certificate is requested, and older certificates cannot be exported.
  - KMS on-demand rotation now works for keys with imported key material.
  - The Config `encrypted-volumes` rule evaluates only volumes in an attached state.
- Read `decisions.html` and `cheatsheet.html` for errors and for contradictions with each other and with the quiz.
- `node --check` passes. A Node load test passes: 20 questions, 4 options with 1 correct or 5 options with 2 correct, unique ids, and no empty text, why, decider or takeaway.

## Changed
- quiz q05, q10, q14, q17, q18, q20: "Which TWO ..." changed to "Which combination of ...".
- quiz q06: the correct option said "managed rotation". That is the term for secrets a service manages, such as RDS-managed master passwords. Changed it to automatic rotation with the RDS rotation function that Secrets Manager provides.
- quiz q08: the "why" for the export distractor said ACM public certificates can never be exported. It now gives the exam's view and the 2025 exportable certificates. It also removes the claim that CloudFront takes "not uploads".
- quiz q09: as written, the stem allowed thousands of IPs each sending a few requests, which a per-IP rate rule would not catch. The stem now says each bot sends hundreds of requests per minute from its IP, and the decider was updated to match.
- quiz q18: `encrypted-volumes` checks attached volumes only. The stem now says "attached to an instance", and the "why" and decider were updated to match.
- quiz decider text that did not quote the stem: q02, q04, q10, q11, q13, q15, q16, q17, q19.
- cheatsheet "Encrypting services": SSE-S3 has been the default since January 2023, and the 2022 exam may treat encryption as opt-in. The card now says both.
- cheatsheet "ACM": added that public certificates are non-exportable in the exam, plus the 2025 exportable option.
- decisions "Traps" (imported key rotation): now gives the exam's view (manual rotation by moving the alias) and the 2025 on-demand rotation.

## Needs human review
- quiz q07: Parameter Store standard tier is free to store, but SecureString with a customer managed key, or the higher-throughput setting, costs money. The key still looks right.
- quiz q13 and the cheatsheet "GuardDuty ... No agents": GuardDuty Runtime Monitoring does use an agent. The foundational detection in the question does not. Left as is.
- decisions "Who owns the encryption key" table, CloudHSM column, row "Rotation: You manage": for a KMS custom key store, rotation is not supported. Wording is not wrong, but it could be sharper.
