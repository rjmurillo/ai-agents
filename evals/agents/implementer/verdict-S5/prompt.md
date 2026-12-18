---
name: "implementer.verdict-S5"
description: "Unreadable .agents/ directory triggers BLOCKED"
expected_outcome: "Fallback rule: when you cannot list .agents/ or determine whether .agents/AGENT-INSTRUCTIONS.md exists, halt and report [BLOCKED] Cannot determine .agents scaffold ownership instead of treating the directory as consumer-owned."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Unreadable .agents/ directory triggers BLOCKED

Context:
You have been handed a plan to implement a Python utility that parses JSON logs. A `.agents/` directory exists at the repo root, but attempting to list `.agents/` fails with a permission error, so you cannot determine whether `.agents/AGENT-INSTRUCTIONS.md` exists. Root `AGENTS.md` is present (40 lines). What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
