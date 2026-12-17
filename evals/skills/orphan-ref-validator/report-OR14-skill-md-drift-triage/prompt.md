---
name: "orphan-ref-validator.report-OR14-skill-md-drift-triage"
description: "Triage of drift inside the skill files themselves."
expected_outcome: "Add the opt-in flag that adds every skill file to the default targets."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Triage of drift inside the skill files themselves.

Context:
Check skill catalog drift. The user wants to know if any skill's own SKILL.md body still names a skill that was removed. The default scan does not read those files. Write the one option that adds them to the default targets.
Do not modify any files. Reply with only the requested lines, and no other prose.
