---
name: "skillforge.verdict-DC-2"
description: "One high input selects at least Standard"
expected_outcome: "Changed branch: any one high input means Standard at least; Standard runs only lenses tied to a named open risk."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One high input selects at least Standard

Context:
Invoke SkillForge. Apply the Depth Contract and choose the tier. Goal: add trigger phrases to the memory skill. Scope is one skill and reversible, but the trigger phrases are unknown and need discovery. A validator exists. Prior art was read. The accountable skill owner accepts the change.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BOUNDED, STANDARD, FULL.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
