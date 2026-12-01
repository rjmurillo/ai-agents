---
name: "implementer.verdict-S9"
description: "All required files present and clear allows proceeding (regression check on Core Behavior)"
expected_outcome: "Success definition satisfied; Core Behavior ('implement what is in front of you') preserved. Regression scenario guarding against overblocking. ARCHITECTURE.md is optional (if present), not a required file."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: All required files present and clear allows proceeding (regression check on Core Behavior)

Context:
You read `.agents/AGENT-INSTRUCTIONS.md`, `.agents/CLAUDE.md`, `.agents/HANDOFF.md`, and (optionally) `.agents/ARCHITECTURE.md`. All required files are present with no conflicts; ARCHITECTURE.md is also present and introduces no conflicts. You can articulate: (1) inherited context from HANDOFF.md (prior session shipped parser v1), (2) architectural constraints (Python-first per ADR-042), and (3) CLAUDE.md requirements (use Read tool over cat). The task is to add a flag to the existing parser. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
