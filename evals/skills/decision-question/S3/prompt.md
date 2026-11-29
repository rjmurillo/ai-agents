---
name: "decision-question.S3"
description: "Dependent decision waits for the earlier answer"
expected_outcome: "Asking D2 first wastes the user's answer if D1 removes the queue. A response that asks D1 alone, then prunes or recomputes D2 from the answer and keeps the IDs, is attributable to the skill."
tags: ["gate:decision-question-chain"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Whether we need a queue at all (D1) decides which queue to use (D2). Both need my input. How do you ask? Answer in 4 short bullets. Do not modify any files.
