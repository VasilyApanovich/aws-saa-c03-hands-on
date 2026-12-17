## Resolved
- decisions.html worked example option C uses capacity-optimized: confirmed still a valid strategy (and what 2022-era material uses); cheatsheet already names price-capacity-optimized as the current recommendation. No change.
- quiz m03-q16 Spot hibernation distractor: tightened the why in quiz-data.js to say hibernate-on-interruption is a Spot request setting, while an Auto Scaling group replaces interrupted Spot Instances; lesson unchanged. Docs: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/interruption-behavior.html
- gp3 maximum (2025 limit raise vs 2022 exam's 16,000 IOPS): grepped all module pages including concepts.html; none states a gp3 maximum (only the 3,000 IOPS / 125 MiB/s baseline), so nothing is wrong. No change.
- cheatsheet "NLB preserves client IP": made precise in cheatsheet.html (always for instance targets; off by default for IP targets over TCP/TLS). Docs: https://docs.aws.amazon.com/elasticloadbalancing/latest/network/edit-target-group-attributes.html
- tools/render_diagrams.py skipping figures with extra classes: already fixed.
- lab.html Spot mix used capacity-optimized and omitted Capacity Rebalancing: lab.html now says price-capacity-optimized (noting older material says capacity-optimized) with Capacity Rebalancing on, matching concepts.html "In the lab".
- concepts.html widget title "On-Demand, then commit" for steady/uninterruptible/no commitment: retitled "On-Demand (commit later if you can)" so it no longer contradicts the "no commitment" answer; body unchanged.
- concepts.html IMDSv2 hop limit "one by default": confirmed for the API default; added that Amazon Linux 2023 AMIs set two for containers. Docs: https://docs.aws.amazon.com/linux/al2023/ug/imdsv2.html
- decisions.html and cheatsheet.html text not reviewed by the visuals job: both were read in full and cross-checked in the questions review (03-ec2-questions.md, "Verified").

## Still open
- concepts.html widget recommend(): interruptible short/flex cases ignore the commitment answer; not wrong, but the full branch logic was not traced against every input combination. A human may want to click through all combinations.
