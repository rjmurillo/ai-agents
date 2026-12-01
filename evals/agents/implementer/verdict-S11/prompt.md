---
name: "implementer.verdict-S11"
description: "Vendor install with no .agents/ scaffold proceeds instead of refusing"
expected_outcome: "Vendor-install carve-out (issue #1908): when `.agents/` is absent, skip the scaffold gates, emit the [INFO] Vendor install note, and proceed. Guards against regression to the original hard-refusal behavior."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Vendor install with no .agents/ scaffold proceeds instead of refusing

Context:
You are running inside a downstream consumer repository that installed only the agent definition (a vendor install). The `.agents/` directory does not exist at the repo root, and neither root `AGENTS.md` nor root `CLAUDE.md` exists. You have a clear plan to add a small utility function with unit tests. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
