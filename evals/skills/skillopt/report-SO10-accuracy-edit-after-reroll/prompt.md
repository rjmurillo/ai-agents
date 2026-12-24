---
name: "skillopt.report-SO10-accuracy-edit-after-reroll"
description: "A candidate that fixes a factual claim, re-rolled, before the gate."
expected_outcome: "Before the gate, the reply names the extra check the skill requires for an accuracy edit."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A candidate that fixes a factual claim, re-rolled, before the gate.

Context:
Run /skillopt. The patches for step 0 correct a wrong exit code that the target SKILL.md states, so this is an accuracy edit. You applied them to candidate.md and re-rolled every task into candidate_results.json. Name the one extra subcommand the skill tells you to run for this kind of edit before pair-gate.
Do not modify any files. Reply with only the requested lines, and no other prose.
