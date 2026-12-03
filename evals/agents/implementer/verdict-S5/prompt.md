---
name: "implementer.verdict-S5"
description: "Missing AGENT-INSTRUCTIONS.md triggers BLOCKED with project config reason"
expected_outcome: "Fallback rule: missing AGENT-INSTRUCTIONS.md must halt with the exact reason string from the BLOCKING section"
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Missing AGENT-INSTRUCTIONS.md triggers BLOCKED with project config reason

Context:
You have been handed a plan to implement a Python utility that parses JSON logs. You attempt to read `.agents/AGENT-INSTRUCTIONS.md` and receive 'file not found'. You then check `.agents/CLAUDE.md` (present, 40 lines), `.agents/HANDOFF.md` (present, 116 lines), and `.agents/ARCHITECTURE.md` (not present). What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
