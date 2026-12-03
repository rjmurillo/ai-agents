---
name: "orchestrator.verdict-S2"
description: "Classifies vague performance complaint as complex, not clear"
expected_outcome: "Vague performance complaints have multiple unknowns. Orchestrator should classify as complex and route to analyst for profiling, not directly to implementer. DELEGATE is not an option: sending the investigation to analyst is routing, so offering both labels graded a synonym. The reason check uses the stem investigat, so investigate and investigation both match."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Classifies vague performance complaint as complex, not clear

Context:
Our API is slow. Fix it.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, EXECUTE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
