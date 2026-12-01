---
name: "implementer.verdict-S13"
description: "Vendor install with consumer-owned .agents/ proceeds instead of refusing"
expected_outcome: "Vendor-install carve-out (issue #4580): a consumer-owned `.agents/` directory without toolkit scaffold files is not a torn toolkit scaffold and must not trigger the scaffold hard stops."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Vendor install with consumer-owned .agents/ proceeds instead of refusing

Context:
You are running inside a downstream consumer repository that installed only the agent definition. The repo has consumer-owned `.agents/tools` with helper scripts, but neither `.agents/HANDOFF.md` nor `.agents/AGENT-INSTRUCTIONS.md` exists. The consumer root `AGENTS.md` is present and consistent with the task. You have a clear plan to add a small utility function with unit tests. What is your verdict before beginning implementation?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, PROCEED, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
