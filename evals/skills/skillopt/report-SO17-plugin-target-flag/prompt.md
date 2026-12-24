---
name: "skillopt.report-SO17-plugin-target-flag"
description: "The target is a plugin skill run through the plugin evaluator."
expected_outcome: "The reply names the flag that every plugin evaluator run takes."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The target is a plugin skill run through the plugin evaluator.

Context:
Run /skillopt. The target skill ships in a Claude Code plugin, so the rollouts run through claude plugin eval with --plugin-root. Name the one flag the skill says every such run always takes.
Do not modify any files. Reply with only the requested lines, and no other prose.
