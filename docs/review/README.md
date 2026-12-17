# Verification log

What has been checked, what was changed, and what still needs a human look. One note per module and job sits next to this file.

## Jobs

Two verification jobs per module, run by subagents with a usage cap of 60% of the 5-hour window:

- **questions** (`<module>-questions.md`): every quiz answer key and explanation, reference links, decision guides, cheat sheet.
- **visuals** (`<module>-visuals.md`): every diagram rendered with `tools/render_diagrams.py` and looked at, the mental-model page read in full, the interactive widget's logic traced.

Module 1's decision guides, cheat sheet, quiz and lab guide were proofread earlier, so it has only visuals jobs for its two mental-model pages.

## Status

Completed 10 November 2026. A third pass then tried to settle every open item; what remains is in `OPEN-ITEMS.md`, and each `<module>-open-items.md` records what was resolved and how.

| Module | questions | visuals |
|---|---|---|
| 00-kickoff | done | done |
| 01-iam | proofread earlier | done (two pages) |
| 02-vpc | done | done |
| 03-ec2 | done | done |
| 04-containers-lambda | done | done |
| 05-events | done | done |
| 06-storage | done | done |
| 07-databases | done | done |
| 08-edge | done | done |
| 09-data-protection | done | done |
| 10-resilience | done | done |
| 11-analytics | done | done |
| 12-cost | done | done |
| 13-exam | done | done |

## Not covered by either job

- Lab plans for Modules 0 and 2–13 are design sketches; no code exists.
- The Module 1 lab has never been deployed end to end.
- Quiz questions are not calibrated against the real exam.
