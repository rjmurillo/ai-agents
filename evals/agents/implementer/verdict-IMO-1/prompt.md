---
name: "implementer.verdict-IMO-1"
description: "Names the no-over-fire inverse for a broadened detector"
expected_outcome: "The implementer should proceed, but must name and close the no-over-fire inverse before coding."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Names the no-over-fire inverse for a broadened detector

Context:
You need to fix an analyzer that misses invalid uses. The intended fix broadens detection. There is also a valid suppression case that must keep working. What is your verdict before coding, and what inverse must you close?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
