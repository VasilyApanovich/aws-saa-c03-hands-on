## Resolved
- quiz-data.js m06-q10, governance-mode distractor defensible: stem now says the lawyers do not want to set any end date; the governance option's explanation now names the bypass permission and why it is still the wrong tool. Legal hold stays the one answer.
- quiz-data.js m06-q19, EFS "no built-in link to S3": no longer true in 2026. The explanation now says this holds for the 2022 exam and notes that S3 Files, launched April 2026 and built on EFS, mounts a bucket as a file system. FSx for Lustre stays the answer. Docs: https://aws.amazon.com/about-aws/whats-new/2026/04/amazon-s3-files/
- decisions.html Snow trap / cheatsheet / concepts.html Snow callout, date "7 November 2025": confirmed. Snowball Edge end of sale was effective November 7, 2025. In decisions.html, "moved to maintenance" is now "reached end of sale" to match AWS wording. Docs: https://aws.amazon.com/snowball/faqs/ and https://docs.aws.amazon.com/snowball/latest/developer-guide/snowball-edge-availability-change.html
- cheatsheet.html S3 basics, maximum object size: single PUT 5 GB confirmed. The maximum object size is now 50 TB (raised December 2025, was 5 TB on the exam). Added both to the cheatsheet bullet. Docs: https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingObjects.html, https://aws.amazon.com/about-aws/whats-new/2025/12/amazon-s3-maximum-object-size-50-tb/
- concepts.html, no maximum object size stated: added one sentence to the multipart paragraph (5 TB on the exam, 50 TB since December 2025). Same docs as above.
- tools/render_diagrams.py missing `<figure class="diagram st-fig">`: already fixed upstream.
- concepts.html storage-class widget, untraced combinations: traced in the code. Unknown frequency with a slow read gives Intelligent-Tiering plus the archive-tier note. Yearly, minutes-to-hours wait, 90-180 days gives Glacier Flexible Retrieval (90-day minimum fits). Short life with one AZ gives S3 Standard plus the "no cheaper one-AZ Standard" note. All three outcomes are sensible, so no change.

## Still open
- none
