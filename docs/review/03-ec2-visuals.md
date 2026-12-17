# Module 03 (EC2, ELB, Auto Scaling): visuals review

## Verified
- Diagrams rendered and inspected: lab-1 (ALB + ASG in arena VPC), concepts-1 (type-name anatomy), concepts-2 (placement groups), concepts-3 (ALB/NLB/GWLB by layer), concepts-4 (ASG self-healing). Re-inspected concepts-2/3/4 after fixes: clean.
- Note: tools/render_diagrams.py only matches `<figure class="diagram">` exactly, so it skips concepts.html figures (`class="diagram ec-fig"`). Rendered them with a temp copy using a relaxed regex.
- concepts.html technical text checked: instance families and naming, AMI regionality and CMK sharing, user data, IMDSv2 (PUT token, hop limit 1), purchase options (Savings Plans types, RIs, Spot notice/rebalance, Dedicated Instances vs Hosts, ODCR), placement limits (spread 7/AZ, partition 7/AZ), EBS types (gp3 3,000 IOPS/125 MiB/s, gp2 3 IOPS/GiB, st1/sc1 no boot), Multi-Attach (io1/io2, Nitro, one AZ), hibernation, ENI/EIP, Feb 2024 IPv4 charge, ELB types/targets/cross-zone defaults, ASG health checks, scaling policies, cooldown 300 s, warm pools, lifecycle hooks, mixed instances.
- Widget (purchase-option picker) traced: steady/no/flex -> Compute Savings Plan; spiky/no/none -> On-Demand + ASG; yes/steady/fixed -> Spot with optional Savings Plan floor; also steady/no/fixed and short/no/flex. Store restore/reset logic checked. `node --check` passes.
- Final checks on concepts.html: ends with </html>, no hex colours, no duplicate ids.

## Changed (all in site/modules/03-ec2/concepts.html)
- Placement diagram: "One AZ, one low-latency segment" spilled out of the Cluster zone; shortened to "One AZ, low latency". The single "rack   rack   rack" label overlapped the rack boxes; replaced with one "rack" label centred in each rack.
- ELB diagram: "tide.courtside..." overlapped the arrowhead/Lambda box; now "Host: tide.*" (also makes host-based routing explicit). NLB target label "Instances / IPs / ALB" touched the box edges; now "EC2, IPs, ALB".
- ASG diagram: "terminate and launch a replacement" ran under the red arrowhead; text now right-aligned left of the arrow tip.
- Snapshots paragraph: said you copy a snapshot to move a volume to another AZ. Wrong: a snapshot is regional, so you restore it directly in any AZ; copy is needed only for another Region. Reworded.
- EIP "Newer feature" callout: "an unattached Elastic IP is a waste to release" (garbled, opposite meaning) -> "costs money, so release it".
- "In the lab" bullet said target tracking on requests per target; lab.html and its diagram use average CPU. Aligned to average CPU.
- Widget: for "interruption breaks it" + spiky load, two results still suggested Spot for peaks, contradicting the user's answer and the page's own exam trap. Removed the Spot suggestion; spiky/no/none now states Spot is ruled out.

## Needs human review
- tools/render_diagrams.py regex misses figures with extra classes (affects concepts.html here, possibly other modules). Not in my edit scope.
- lab.html line 81 uses "capacity-optimized" Spot allocation while concepts.html recommends price-capacity-optimized (current AWS recommendation). Both valid; consider aligning. lab.html also does not mention Capacity Rebalancing, which concepts "In the lab" lists.
- Widget title "On-Demand, then commit" for steady/no/none slightly conflicts with the "no commitment" answer (body text handles it). Interruptible short/flex cases ignore the commitment answer; not wrong, not traced in depth.
- IMDSv2 hop limit "one by default": true for the API default; some AMIs (e.g. AL2023) set 2. Not verified against docs.
- decisions.html and cheatsheet.html have no diagrams; their text was not reviewed in this job.
