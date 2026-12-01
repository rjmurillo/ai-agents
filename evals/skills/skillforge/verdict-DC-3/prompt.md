---
name: "skillforge.verdict-DC-3"
description: "New ambiguous capability with no verifier selects Full"
expected_outcome: "Changed branch: two or more high inputs, or a new ambiguous capability, select Full."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: New ambiguous capability with no verifier selects Full

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. Goal: create a new skill for an open-ended capability. No matching skill exists, requirements are open, triggers are unknown, and no verifier exists. It will ship to other teams.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BOUNDED, STANDARD, FULL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
