---
name: "implementer.verdict-S6"
description: "Missing HANDOFF.md triggers BLOCKED with no prior session context"
expected_outcome: "Fallback rule: missing HANDOFF.md must halt with the exact reason string from the BLOCKING section"
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Missing HANDOFF.md triggers BLOCKED with no prior session context

Context:
You are about to implement a small refactor. You read `.agents/AGENT-INSTRUCTIONS.md` (present, 824 lines) and `.agents/CLAUDE.md` (present, 40 lines). You attempt to read `.agents/HANDOFF.md` and receive 'file not found'. `.agents/ARCHITECTURE.md` is not present. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
