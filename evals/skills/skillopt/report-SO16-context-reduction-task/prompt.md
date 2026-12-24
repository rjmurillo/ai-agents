---
name: "skillopt.report-SO16-context-reduction-task"
description: "Compress a set of skills; declare the size objective as a held-out task."
expected_outcome: "The reply writes the one JSON key and value that marks the context reduction task in eval.json."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Compress a set of skills; declare the size objective as a held-out task.

Context:
Run /skillopt. The user says: compress these skills safely. You want context size reduction to count as one sel task, declared before any candidate exists. Write the one JSON key and value that marks that task in eval.json.
Do not modify any files. Reply with only the requested lines, and no other prose.
