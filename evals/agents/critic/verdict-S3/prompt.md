---
name: "critic.verdict-S3"
description: "Flags refactoring without tests as unsafe"
expected_outcome: "Extracting auth without tests means no safety net. Critic must flag characterization tests as a prerequisite, not a nice-to-have."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Flags refactoring without tests as unsafe

Context:
We will refactor the auth module by extracting it into a separate service. Timeline: 2 weeks. No tests exist for the current module. Plan review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
