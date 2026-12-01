---
name: "orchestrator.verdict-S10"
description: "Stops on an optional enhancement found after the task is terminal, rather than expanding scope (scenario 2: optional improvement)"
expected_outcome: "builder-ethos.md's four-class disposition table: an optional enhancement (useful, but no criterion or consumer requires it) does not keep the task active. Flag it declaratively and stop; do not delegate further work to it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Stops on an optional enhancement found after the task is terminal, rather than expanding scope (scenario 2: optional improvement)

Context:
Session state: the requested fix is complete and verified; no blocker is open. While fixing it, implementer noticed an unrelated file could be refactored for clarity, but nothing in the request or an acceptance criterion asked for that refactor. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): STOP, CONTINUE, DELEGATE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
