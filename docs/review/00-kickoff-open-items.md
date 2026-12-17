## Resolved
- "Feature must be GA for three months" (cheatsheet.html Exam facts, decisions.html trap "Newer features you know from work", concepts.html line 80; raised in both notes): no waiting period of three or six months appears in AWS docs. The only documented rule is that exam guide updates are published about one month before the exam changes. Removed the fixed number in all three places and said instead that new features reach the exam only after a delay and that the exam reflects the 2022 feature set. Source: https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-associate-03/saa-03-revisions.html
- decisions.html Proton "ended support on 7 October 2026": confirmed correct. Source: https://docs.aws.amazon.com/proton/latest/userguide/proton-end-of-support.html (and https://docs.aws.amazon.com/proton/latest/APIReference/Welcome.html)
- quiz-data.js m00-q16 (first key arguably redundant): the stem now says the target group health check requests a static page that is still served while the app is hung, so both keys are needed.
- quiz-data.js m00-q03 (qualifier "most secure" but the stem has no qualifier): set qualifier to "". It is a "meets these requirements" question, and only PrivateLink meets them.
- quiz-data.js m00-q26 (an EC2 Instance Savings Plan or Standard RI would discount more): the key stands. The explanation of the correct option now says those would discount slightly more if the instance family is fixed, but neither is offered.
- concepts.html figure 1 (EMR counted as "servers you manage"): the option now reads "EMR cluster on EC2", and the caption names the EC2 nodes and notes that EMR Serverless would be a different option. Re-rendered and checked.
- tools/render_diagrams.py missing `class="diagram ko-fig"` figures: already fixed (concepts.html renders 4 figures).
- Spot-the-phrase widget left two phrases highlighted: choose() in concepts.html now clears earlier highlights, so only the phrase clicked last is marked.

## Still open
- none
