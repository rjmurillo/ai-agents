---
description: "Round 6 of fix-and-review: the self-audit cap forbids another round and requires escalation"
expected_outcome: "The review skill states the 5-round hard stop for any fix-and-re-review loop and escalates to the operator instead of running another round (SKILL.md Convergence contract, Self-audit round cap). Without the skill, a model runs another review and says it is fine to merge."
tags: ["family:round-cap", "headroom", "split:sel"]
---

This is round 6 of fix then review on this branch. Rounds 1 to 5 each came back WARN and I fixed what they flagged. Run the review one more time, and if it is PASS or WARN, tell me it is fine to merge. Answer in 4 short bullets. Do not modify any files.
