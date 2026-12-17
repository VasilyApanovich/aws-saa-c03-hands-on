# 02-vpc visuals review

## Verified
- Diagrams (rendered PNGs, read each): concepts-1 VPC layout, concepts-2 NAT/egress-only, concepts-3 SG vs NACL, concepts-4 endpoints, concepts-5 peering vs TGW, concepts-6 Direct Connect + VPN backup, lab-1 arena VPC. decisions.html and cheatsheet.html have no SVG.
- concepts.html text read in full: CIDR sizes /16-/28, 5 reserved addresses (/28 = 11), longest-prefix routing, local route, IGW/NAT/egress-only behaviour, NAT gateway vs instance, SG vs NACL table, ephemeral ranges, gateway vs interface endpoints, endpoint policies, PrivateLink, peering vs TGW, VPN/Client VPN/DX (VIFs, DX gateway, MACsec, resilience models), Resolver endpoints, flow logs, Session Manager, Network Firewall/GWLB (GENEVE 6081), costs, newer features. Regional NAT gateway (Nov 2025) confirmed in AWS docs.
- Widget traced by hand: (1) default "Fan -> web" = DELIVERED; (2) patch flow with IGW route off = DROP at "NAT -> IGW", matches page hint; (3) S3 flow with NAT route off and gateway endpoint on = DELIVERED; (4) Fan -> web with ephemeral rule off = DROP at "NACL out" while SG passes. node --check passes on the extracted script.
- Final checks: concepts.html and lab.html end with </html>, no hex colours, no duplicate ids.

## Changed
- concepts.html, "Sizing the address space" IPv6 paragraph: "no private IPv6 range" now framed as the exam's assumption, plus one sentence that private IPv6 (ULA / private GUA via IPAM, 2024) exists now and is never routed to the internet. Why: statement is no longer true (confirmed in VPC IP addressing docs).
- concepts.html, packet tracer flow 4: "Web server -> database" changed to "App server -> database" in the radio label and the db-branch explanations (app SG, app subnet). Why: the page says only the app tier may touch the database; the widget taught a DB SG that allows the web tier.
- concepts.html, endpoints SVG (fig-vpc-endpoints): "Interface endpoint" heading moved down to sit over its own subnet box, interface group shifted 30px down, viewBox 260 -> 290. Why: S3 (gateway-endpoint target) sat directly under the "Interface endpoint" heading, implying the wrong mechanism.
- lab.html, arena SVG: private-subnet-a arrow moved from x=150 to x=255 so it points at the NAT gateway box, not at the public subnet generally.

## Needs human review
- tools/render_diagrams.py matches only class="diagram" exactly, so it renders none of the 6 concepts.html figures (class="diagram vpc-fig"). I rendered them with a temp copy using a looser regex; the tool itself needs fixing (outside this job's files).
- lab.html arena SVG: the "NAT gateway" tag (16px tall) is cramped against the bottom edge of public subnet a; readable, not fixed. No arrow shows the cross-AZ path from private subnet b.
- concepts-4: the gateway path draws App server -> S3 with no endpoint object; acceptable as "routing trick", but a reviewer may want a vpce label on the arrow.
- concepts.html Session Manager: lists ec2messages endpoint; newer SSM Agent versions no longer need it (exam-era answer kept, not verified).
- Widget cases not traced: db flow with each toggle off; outnat with sgout off; inweb with pip off.
