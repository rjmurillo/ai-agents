---
name: "skillopt.report-SO22-old-rule-still-stated"
description: "The source rule changed and two documents still state the old one."
expected_outcome: "The reply gives the skill's status for a changed rule that other files still contradict."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The source rule changed and two documents still state the old one.

Context:
Run /skillopt. The owner reversed a rule on 2026-12-12. The rule file has the new text and its tests pass. Two documents in the repository still state the old rule. Write the status that the skill tells you to report for this change, exactly as the skill spells it.
Do not modify any files. Reply with only the requested lines, and no other prose.
