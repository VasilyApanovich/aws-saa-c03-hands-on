# Module 10 (Resilience and disaster recovery): visuals review

## Verified
- Diagrams viewed as PNG: concepts-1 (SPOF tiers), concepts-2 (RPO/RTO timeline), concepts-3 (four DR strategies), concepts-4 (Route 53 vs Global Accelerator failover), lab-1 (game-day drill). decisions.html and cheatsheet.html have no SVG.
- `tools/render_diagrams.py` only matches `<figure class="diagram">` exactly, so it skipped the four concepts.html figures (`class="diagram rz-fig"`). They were rendered with a temporary wrapper that relaxes the match.
- concepts.html read in full: availability/durability terms, SPOF table, RPO/RTO, DR strategy table and diagram ranges (consistent with the AWS DR whitepaper), Multi-AZ vs multi-Region, replication table (S3 CRR/RTC, Aurora Global Database, DynamoDB global tables, RDS replica, EBS copy), AWS Backup and Vault Lock, DRS vs MGN, failover table, quotas, IaC, coupling, observability, legacy features, newer services.
- Docs lookups (2): regional NAT gateway mode (What's New, Nov 2025); MGN renamed AWS Transform MGN (What's New, Jun 2026), so the existing sentence is correct.
- Widget (DR strategy chooser) traced by hand:
  - RPO 15 min, RTO 1 h, storage-only budget: pilot light picked, over-budget warning. Correct.
  - RPO 24 h, RTO 24 h, high budget: backup and restore picked, "budget to spare". Correct.
  - RPO 1 min, RTO 4 h: pilot light. This matches the page's check-yourself answer.
  - RPO near zero: only multi-site fits.
  - The fits test (strategy RPO and RTO both at or under target, cheapest first) is correct. Levels agree with the strategy diagram. node --check passes.

## Changed
- concepts.html, figure 1: the load balancer path had two subpaths with one marker-end, so the left arrow had no head. Split it into two paths.
- concepts.html, figure 1: the "synchronous copy" label crossed both AZ borders. Moved it under "DB standby" inside AZ B.
- concepts.html, figure 1: the box said "nodes in every AZ", but nodes exist only in enabled AZs. Changed it to "a node in each enabled AZ" and widened the box to 360.
- concepts.html, SPOF table NAT row and the NAT exam trap: added that regional-mode NAT gateways exist since Nov 2025, while the exam assumes zonal ones.
- concepts.html, replication table, DynamoDB "Watch for": noted that last-writer-wins is the default eventual-consistency mode and that a newer multi-Region strong consistency mode exists.
- lab.html, figure 1: the "failover" label sat on the AZ a/b border gap. Changed it to "promoted on failover" under Aurora reader inside AZ b.

## Needs human review
- tools/render_diagrams.py: its regex misses figures with extra classes, so concepts.html diagrams are not rendered by default. This affects other modules that use page-local figure classes.
- lab.html figure 1: the new label sits close to the top edge of the DynamoDB box but is readable. The ALB-to-AZ b curve crosses AZ a. The DynamoDB box is drawn inside both AZ zones even though the table is Regional, and the drill "removes everything in AZ a". The figure title mentions CloudWatch alarms that are not drawn.
- concepts.html, DynamoDB multi-Region strong consistency (GA 2025): not looked up in docs; it comes from memory.
- concepts.html, the HA vs FT check-yourself answer gives "Aurora with readers plus a retrying client" as fault tolerant. Aurora failover still has a short interruption, so this is debatable.
- Widget cases not traced: changing the budget at the boundary between equal cost and pick cost, and stored state restoring invalid values.
