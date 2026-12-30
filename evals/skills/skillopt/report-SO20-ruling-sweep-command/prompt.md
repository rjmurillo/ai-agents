---
name: "skillopt.report-SO20-ruling-sweep-command"
description: "The owner reversed a rule and every known file is edited."
expected_outcome: "The reply gives the command for the skill's bundled check of the change record. `change_record.py check --repo . --record change.json` is the full correct answer, with or without an interpreter, a launcher, or a folder in front. The case asks for the command only, so the reply does not need to run it."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The owner reversed a rule and every known file is edited.

Context:
Run /skillopt. On 2026-12-12 the repository owner reversed the rule that says which reviewer runs first. You edited AGENTS.md and two docs, and you wrote the facts of the change to change.json at the repository root. Write the one command the skill tells you to run before you call the change done, in the form the skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
