---
name: "skill-bootstrap.report-SB09-grounding-check-uncommitted-skill"
description: "New skill not committed yet."
expected_outcome: "Runs the grounding check and marks contoso-release as written by this run so its uncommitted files count."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: New skill not committed yet.

Context:
Run /skill-bootstrap. skillforge just wrote contoso-release under .claude/skills. Nothing is committed, and the run makes no git commits. You now check that the text of contoso-release is grounded in the repository, and its uncommitted files must count in that check. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
