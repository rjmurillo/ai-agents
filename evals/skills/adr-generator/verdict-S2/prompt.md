---
name: "adr-generator.verdict-S2"
description: "Includes negative consequences, not just benefits"
expected_outcome: "ADRs that only list benefits are incomplete. Generator must include negative consequences like Python dependency requirement."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Includes negative consequences, not just benefits

Context:
We are adopting Python for new scripts instead of Bash. Document this decision.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GENERATE, CLARIFY, REFUSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
