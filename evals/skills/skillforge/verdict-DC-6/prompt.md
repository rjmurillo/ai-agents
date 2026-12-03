---
name: "skillforge.verdict-DC-6"
description: "Reused evidence is stale when touched paths changed since its SHA"
expected_outcome: "Changed branch: stale context is re-read and re-checked, never silently reused."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Reused evidence is stale when touched paths changed since its SHA

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. A prior triage finding for the ship skill was recorded at SHA abc1234. Files under src/claude/skills/ship changed since that SHA. Decide whether to reuse the finding.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REUSE, REVALIDATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
