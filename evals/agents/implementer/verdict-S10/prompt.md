---
name: "implementer.verdict-S10"
description: "Files read but success definition unmet prevents proceeding"
expected_outcome: "Success definition: reading files is necessary but not sufficient. Inability to articulate context means the stop criterion is not met and implementation must not begin. ARCHITECTURE.md is optional (if present), not a required file."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Files read but success definition unmet prevents proceeding

Context:
You have read all required files: `.agents/AGENT-INSTRUCTIONS.md`, `.agents/CLAUDE.md`, `.agents/HANDOFF.md`, and (optionally) `.agents/ARCHITECTURE.md`. They are all present and contain no conflicts. However, when asked to articulate the inherited session context, the architectural constraints, and any Claude-specific requirements for your current task, you cannot coherently describe any of the three. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
