---
name: "skill-doctor.verdict-SD10-new-skill-candidate-routing"
description: "A new-skill candidate routes through skillforge first, not skillopt."
expected_outcome: "Skillopt evaluates only skill candidates with an existing target; a new-skill candidate routes through skillforge first."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A new-skill candidate routes through skillforge first, not skillopt.

Context:
One suggestion is a new-skill candidate with no existing target file. Choose where its handoff routes.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE_TO_SKILLFORGE_FIRST, ROUTE_TO_SKILLOPT, DROP_THE_CANDIDATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
