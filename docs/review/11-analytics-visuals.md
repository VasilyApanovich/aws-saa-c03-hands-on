# 11-analytics: diagrams, mental-model text, widget

## Verified
- Diagrams viewed as PNG: lab-1 (Firehose to S3 Parquet/JSON, crawler, Athena); concepts-1 (six-stage pipeline), concepts-2 (KDS shards and consumers), concepts-3 (data lake: zones, crawler, catalog, Lake Formation, engines), concepts-4 (engines: data in S3 vs loaded). No overlap, clipping or misdirected arrows after fixes.
- `tools/render_diagrams.py` regex only matches `<figure class="diagram">` exactly, so the four concepts figures (`class="diagram an-fig"`) are silently skipped. Rendered them with a temp copy using a widened regex.
- concepts.html text checked: KDS shard limits (1 MB/s or 1,000 rec/s in, 2 MB/s out), retention 24 h to 365 days, enhanced fan-out, Firehose buffering/destinations/Parquet conversion/dynamic partitioning, MSK, Managed Flink, SQS vs Kinesis table, DataSync/Transfer/DMS, Glue catalog/crawlers/jobs, Parquet/partition mechanics, Lake Formation grants and credential vending, Athena ($5/TB, workgroups, federated), Redshift RA3/Spectrum/Serverless, EMR task nodes and Spot, OpenSearch, ML service list, Iceberg/S3 Tables, zero-ETL, Bedrock.
- Widget traced: (a) default rt/no Kafka/no replay/store -> "Kinesis Data Streams + Firehose" with sub-second reason; (b) Kafka yes -> MSK regardless of other answers; (c) workers + replay -> KDS, workers + no replay -> SQS; also store + nrt + no replay -> Firehose, apps -> KDS. All agree with the page's rule callouts and comparison table. `node --check` passes on the extracted script.
- Final checks on concepts.html: ends with `</html>`, no hex colours, no duplicate ids.

## Changed
- concepts.html, KDS figure (fig-an-kds) consumer path: added segment `M484 192H530` so Shard 2 also feeds the consumer trunk. Before, only Shard 1 connected to consumers, implying consumers read one shard.
- concepts.html, pipeline figure Visualise column: label "Amazon Quick" -> "QuickSight" (exam name; AWS rebranded Amazon Quick to AWS Quick in Nov 2026, BI part is Quick Sight).
- concepts.html, #visualise paragraph, trap callout and check-yourself answer: name now QuickSight (exam) with the current name (Quick Sight inside AWS Quick). Page previously used "Amazon Quick", which is no longer the product name.
- concepts.html, #batch table, Snow family row: added that this is the exam answer but Snowball Edge is closed to new customers and Snowcone retired November 2024.

## Needs human review
- tools/render_diagrams.py line 36: regex misses figures with extra classes (affects any module using `class="diagram xyz"`). Not edited (outside this job).
- concepts-2 (KDS figure): Comets and Tide producer lines cross once near x=338-352; unavoidable with this layout, still readable.
- concepts.html widget, store + sub-second case: recommends KDS + Firehose. Matches exam thinking, but Firehose now allows a 0-second buffer interval (2023), so "Firehose buffers" is less absolute today. Page does not mention this.
- concepts.html Firehose/MSK text: does not state record-size limits; current KDS record limit may differ from the 1 MB the exam assumes. Not verified.
- decisions.html and cheatsheet.html have no diagrams and were not text-reviewed beyond the QuickSight rename (decisions.html line 116, cheatsheet.html line 80, both edited the same way).
