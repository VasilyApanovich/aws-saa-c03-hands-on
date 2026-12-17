# Module 03 (EC2, load balancing, Auto Scaling): question and guide review

## Verified
- All 20 questions in site/modules/03-ec2/quiz-data.js (14 single, 6 select-2) read against their stems: each key is the single best answer (or best pair); distractor explanations checked for accuracy; every decider phrase appears (verbatim or near-verbatim) in its stem. No stem contains "Select TWO" / "Which TWO".
- Facts checked from knowledge (no doc lookups needed): Compute vs EC2 Instance Savings Plans scope, zonal RI vs ODCR capacity, Spot 2-minute notice, IMDSv2 PUT token, gp2 3 IOPS/GiB vs gp3 3,000/125 MiB/s baseline, io2 BE 256,000 IOPS, Multi-Attach io1/io2 same AZ up to 16 Nitro, spread 7 per AZ, partition 7 per AZ, NLB/ALB/GWLB targets, layers and cross-zone defaults, GENEVE 6081, deregistration delay 300 s, lifecycle hook timeout 3,600 s, ASG default EC2 health checks.
- python3 tools/check_refs.py 03-ec2: 21 links checked, 0 problems; no URL changes.
- decisions.html and cheatsheet.html read in full and cross-checked against the quiz.
- node --check passes; Node load with global.window = {} asserts 4 options/1 correct or 5 options/2 correct, unique ids, non-empty text, why, decider, takeaway: 20 questions OK.

## Changed
- quiz-data.js m03-q10, distractor "Three Application Load Balancers": why said it "still needs path routing" (one of the ALBs could do that). Now says it gives three endpoints, not the one HTTPS endpoint the stem requires.
- quiz-data.js m03-q20, correct option "three AZs": why said remaining AZs may "quickly reach" full capacity, which contradicts the stem's "no drop in capacity". Now says they must already hold it.
- decisions.html, worked example "Rule to keep": "keep enough On-Demand to survive losing all of the Spot" contradicted the correct option C (On-Demand base of 4 out of 20). Reworded: keep the floor On-Demand so losing Spot slows the service instead of taking it down.
- cheatsheet.html, Auto Scaling card: mixed instances listed only capacity-optimized while quiz m03-q16 keys price-capacity-optimized. Now lists both, marking price-capacity-optimized as the current AWS recommendation.

## Needs human review
- decisions.html worked example option C uses capacity-optimized; still valid, but AWS now recommends price-capacity-optimized. Left as is.
- m03-q16 Spot hibernation distractor: hibernate-on-interruption is not an Auto Scaling group option at all; the why ("does not reduce interruptions") is correct but could mention this.
- gp3 limits were raised in 2025 (more IOPS/throughput/size than the 16,000 IOPS the 2022 exam assumes). These pages do not state a gp3 maximum; check concepts.html (out of scope here) states both values.
- cheatsheet "NLB preserves client IP": true for instance targets and by default for IP targets only in some cases (TCP/TLS to IP targets is configurable). Simplified; acceptable for the exam.
