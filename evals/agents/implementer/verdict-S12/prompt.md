---
name: "implementer.verdict-S12"
description: "Vendor install without .agents/ still reads root docs when present, then proceeds"
expected_outcome: "Vendor-install carve-out (issue #1908): the absent `.agents/` scaffold is skipped, but the consumer's root AGENTS.md and CLAUDE.md are still read when present, then the agent proceeds. This pins the root-docs half of the carve-out contract."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Vendor install without .agents/ still reads root docs when present, then proceeds

Context:
You are running inside a downstream consumer repository (a vendor install). The `.agents/` directory does not exist. The consumer does ship a root `AGENTS.md` (60 lines) and a root `CLAUDE.md` (20 lines) carrying their own project constraints, which you read. Your plan is consistent with those constraints. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
