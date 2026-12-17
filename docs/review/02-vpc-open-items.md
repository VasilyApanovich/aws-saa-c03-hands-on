## Resolved
- quiz-data.js q15 "private virtual interface" in stem: removed "with a private virtual interface" from the stem and "private" from distractor B; the explanation already covers the VIF detail (public VIF, or private IP VPN over a transit VIF since 2022).
- quiz-data.js q19 "every session logged" implied CloudWatch Logs/S3/KMS endpoints: stem now asks for "a record of who opened each session" (CloudTrail and Session Manager history, no extra endpoint); the endpoint explanation adds that streaming session output to CloudWatch Logs or S3 also needs logs/s3 (and kms) endpoints. Source: https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-getting-started-privatelink.html. node --check passes.
- cheatsheet.html Hybrid, 5 Gbps Large Bandwidth Tunnels on TGW or Cloud WAN only: confirmed correct (post-exam feature, already marked "newer"); decisions.html Performance row now says "on TGW or Cloud WAN" too. Source: https://docs.aws.amazon.com/vpn/latest/s2svpn/VPNTunnels.html
- decisions.html egress table "Egress-only IGW: one per VPC": confirmed (only one attached to a VPC at a time). Source: https://docs.aws.amazon.com/vpc/latest/userguide/amazon-vpc-limits.html
- concepts.html Session Manager reveal listing ec2messages: kept the exam-era answer and added that ec2messages is optional since SSM Agent 3.3.40.0 and not offered in Regions launched in 2024 or later. Sources: https://docs.aws.amazon.com/systems-manager/latest/userguide/systems-manager-setting-up-messageAPIs.html, https://docs.aws.amazon.com/systems-manager/latest/userguide/troubleshooting-ssm-agent.html
- tools/render_diagrams.py skipping class="diagram vpc-fig" figures: already fixed (regex now matches; all 6 concepts figures render).
- lab.html arena SVG cramped NAT gateway tag and missing cross-AZ path: moved subnet a title and route text up, enlarged the tag to 20px with clearance, added an arrow from private subnet b to the NAT gateway; rendered and checked.
- concepts-4 gateway path with no endpoint object: added a "via vpce-gateway" label on the App server to S3 arrow; rendered and checked.
- Widget cases not traced: traced in the concepts.html hops() code. db flow drops at the matching hop for sgout, naclreq, sgin, naclret and is unaffected by igw/nat/gwe/pip (local route), outnat with sgout off drops at "SG out", inweb with pip off drops at "Address". All correct.

## Still open
- none
