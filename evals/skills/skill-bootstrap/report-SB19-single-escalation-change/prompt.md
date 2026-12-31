---
name: "skill-bootstrap.report-SB19-single-escalation-change"
description: "One merged change supports a proposed type of instruction change."
expected_outcome: "The reply gives the skill's label for a type with one instance and does not carry the type forward."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One merged change supports a proposed type of instruction change.

Context:
Run /skill-bootstrap. You mine the merged history for the kinds of instruction change that this team repeats. One merged pull request changed who receives a stuck request. You find no second one. Write the label that the skill gives this candidate type, exactly as the skill spells it, and say in one line whether the type goes forward.
Do not modify any files. Reply with only the requested lines, and no other prose.
