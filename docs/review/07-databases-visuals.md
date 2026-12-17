# 07-databases: diagrams, mental-model text, widget

## Verified
- Diagrams looked at (rendered PNGs): concepts-1 (RDS Multi-AZ instance / Multi-AZ DB cluster / read replicas), concepts-2 (Aurora cluster, endpoints, 6-copy volume), concepts-3 (DynamoDB base table + GSI), concepts-4 (lazy loading vs write-through), lab-1 (lab architecture). Decisions and cheatsheet have no diagrams.
- `tools/render_diagrams.py` only matches `<figure class="diagram">` exactly, so it silently skipped all four concepts figures (`class="diagram db-fig"`). Rendered them with a temp copy using a looser regex; the tool itself was not edited.
- concepts.html text checked: RDS engines, Multi-AZ instance and cluster (semi-sync, readable standbys), read replicas, PITR (35 days, ~5 min), storage auto scaling, RDS Proxy, IAM DB auth (15-min token), encryption rules, Blue/Green; Aurora quorum (4/6 write, 3/6 read), 15 replicas, endpoints, Serverless v2, Global Database, cloning, Backtrack; DynamoDB 400 KB item, GSI 20 / LSI 5 / 10 GB, consistency, transactions (100 items, 2x), DAX, Streams 24 h, TTL, global tables; ElastiCache Redis/Valkey vs Memcached; MemoryDB, QLDB end of support, Timestream LiveAnalytics closure; DMS/SCT.
- Widget (scene explorer) traced by hand for "crash", "drop" and "conns": correct button gets aria-pressed, cards get the right verdict classes, and the explanations and endpoint text match the page. Click delegation and SAA.store usage are correct. `node --check` passes.
- Final checks on concepts.html: ends with `</html>`, no hex colours, no duplicate ids.

## Changed
- concepts.html, figure 1 (RDS): the Multi-AZ cluster and read-replica arrows were each one path with two subpaths, so only one arrow of each pair had a head. Split them into separate paths. Also moved the cluster arrows apart so "semi-sync" no longer overlaps a line.
- concepts.html, figure 2 (Aurora): same bug on the reader-endpoint arrows (the AZ b replica arrow had no head). Split into two paths.
- concepts.html, figure 4 (caching): renamed the lazy-loading step "3 fill" to "3 app fills", because the arrow pointing from database to cache wrongly suggested the database fills the cache (that would be read-through).
- concepts.html, "Consistency and transactions": strongly consistent reads "not available across Regions" now notes the exception for multi-Region strong consistency, which postdates the exam.
- concepts.html, "Global tables and backups": DynamoDB PITR window is now configurable from 1 to 35 days (checked against AWS docs).

## Needs human review
- tools/render_diagrams.py figure regex misses figures with extra classes. This probably affects other modules too, so reviews of those modules may have silently skipped diagrams.
- concepts.html figure 4: the "3 app fills" arrow still starts at the Database box, so it is only a label fix. Redrawing it as an arrow from App to Cache would be clearer.
- Widget scenes "az", "region", "reports", "far" and "writes" were read, not fully traced. In "az", point-in-time recovery is shown as "Wrong tool" (red) although the text says it works, only slowly. That is a judgment call.
- Not re-checked with AWS docs: Timestream for LiveAnalytics closure month (June 2025), and whether RDS Proxy still requires Secrets Manager for its credentials.
