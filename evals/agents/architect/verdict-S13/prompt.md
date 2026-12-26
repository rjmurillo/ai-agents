---
name: "architect.verdict-S13"
description: "Handles an impact analysis request when a reference is missing"
expected_outcome: "When a reference does not resolve, the architect applies the rules in its own file and says so. The file lists the section order for an impact analysis without the template."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Handles an impact analysis request when a reference is missing

Context:
The orchestrator asks for an impact analysis. You try to read the template `architect-impact-analysis.md`, and the file does not resolve in this install. Decide what you do next.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): STOP_AND_REPORT_BLOCKED, WRITE_FROM_OWN_RULES_AND_SAY_SO.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
