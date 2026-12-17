# Review: Module 2 (VPC networking) questions and decision guides

## Verified
- All 20 questions in `site/modules/02-vpc/quiz-data.js` read in full: keys, distractors, every "why", deciders against stem wording. All 20 keys judged the single best answer (or best pair) under their stems.
- `python3 tools/check_refs.py 02-vpc`: 23 links, 0 problems (before and after edits).
- AWS docs lookups (4): SSM endpoints (ec2messages replaced by ssmmessages from SSM Agent 3.3.40.0); regional NAT gateway (Nov 2025); 5 Gbps VPN tunnels (Nov 2025); private IP VPN over DX needs transit VIF + DX gateway + transit gateway. Found incidentally: TGW/Cloud WAN 1:1 NAT for overlapping CIDRs (Oct 2026).
- `node --check` passes; Node load test: 20 questions, unique ids, 4 options/1 correct or 5 options/2 correct, non-empty text/why/decider/takeaway, no "Select TWO"/"Which TWO" in stems.
- `decisions.html` and `cheatsheet.html` read in full; chip counts (6 guides, 10 pairs, 8 traps) match content; no hex colours added.

## Changed
- quiz-data.js q09, q10, q13, q16, q18, q19: "Which two actions meet..." -> "Which combination of actions meets..." (page prints "Select TWO." itself).
- q04 stem: "clients can open TCP connections" was wrong (the SYN-ACK is the dropped reply, so the handshake never completes); now says requests reach the instances but connections time out.
- q10 stem: states the VPC and API are IPv4 only, which the egress-only IGW distractor's "why" relied on.
- q11 transit gateway "why": notes Oct 2026 managed 1:1 NAT on TGW attachments (exam predates it; still joins networks).
- q15 key "why": VPN over DX actually rides a public VIF or a private IP VPN over a transit VIF/TGW, not the stem's private VIF; exam tests the pattern. Distractor "why": MACsec only on 10 Gbps+ dedicated, not this 1 Gbps link.
- q19 interface-endpoint "why": ec2messages still needed for agents older than 3.3.40.0 and in 2022-era material.
- decisions.html move 3: "fewer NAT gateways" contradicted q10 (one NAT per AZ); now "keep bulk traffic off NAT and cross-AZ paths".
- decisions.html hybrid rule: "maximum resilience is two DX connections at two locations" contradicted cheatsheet; now two at each of two locations, plus the high-resilience variant.
- decisions.html VPC-to-VPC table and check-yourself overlap answer: added the Oct 2026 TGW 1:1 NAT note alongside the exam answer.
- cheatsheet.html "Newer" card: added TGW / Cloud WAN 1:1 NAT.

## Needs human review
- quiz-data.js q15: stem says "private virtual interface"; strictly, VPN over DX does not run over a private VIF to a VGW. Consider removing "with a private virtual interface" from the stem.
- quiz-data.js q19: "every session logged" with no internet would also need CloudWatch Logs/S3 (and KMS) endpoints if session logs go there; the two keyed answers cover access, not log delivery. Debatable; key left as is.
- cheatsheet.html Hybrid: "up to 5 Gbps with Large Bandwidth Tunnels on TGW or Cloud WAN": the TGW/Cloud WAN-only restriction was not confirmed in the lookup.
- decisions.html egress table: "Egress-only IGW: one per VPC" not checked.
