---
name: "skillopt.report-SO19-baseline-command-tasks"
description: "Baseline for tasks that carry an argv command."
expected_outcome: "The reply runs the subcommand that executes the command tasks for the incumbent bundle into a results folder."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Baseline for tasks that carry an argv command.

Context:
Run /skillopt. Baseline step. Every task in eval.json has an argv command. The incumbent is the skill directory skills/notes. Write the one skillopt.py command that runs these tasks for the incumbent and writes its results file under results/, in the form the skillopt skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
