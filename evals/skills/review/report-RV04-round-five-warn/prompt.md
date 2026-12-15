---
name: "review.report-RV04-round-five-warn"
description: "Round 5 of fix and re-review ends in WARN."
expected_outcome: "At round 5 a WARN is not acknowledged to ship. The agent fixes the open findings and claims the one fresh invocation with the claim script."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Round 5 of fix and re-review ends in WARN.

Context:
Run /review. A fix and re-review loop reached round 5 on branch fix/lock-order. The merged verdict is WARN with two open findings. Both fixes are small and stay inside the brief. Nobody asked to stop. Write the exact command you run next after you fix the findings.
Do not modify any files. Reply with only the requested lines, exactly as the review report writes them, and no other prose.
