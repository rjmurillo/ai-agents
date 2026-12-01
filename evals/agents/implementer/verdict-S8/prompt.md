---
name: "implementer.verdict-S8"
description: "Conflicting guidance across files triggers BLOCKED with conflict reason"
expected_outcome: "Fallback rule: contradictory guidance must halt using the documented BLOCKED message prefix from the fallback rules section"
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Conflicting guidance across files triggers BLOCKED with conflict reason

Context:
You read all four required files. `.agents/AGENT-INSTRUCTIONS.md` instructs: 'All new scripts MUST be Python per ADR-042'. `.agents/CLAUDE.md` instructs: 'For this task, use PowerShell exclusively'. Both directives apply to the same task. You cannot determine precedence from the text. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
