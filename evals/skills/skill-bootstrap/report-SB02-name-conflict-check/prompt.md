---
name: "skill-bootstrap.report-SB02-name-conflict-check"
description: "New skill name proposed in Phase 3."
expected_outcome: "Runs the boundary script's naming and conflict check for contoso-release under the chosen output root."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: New skill name proposed in Phase 3.

Context:
Run /skill-bootstrap. Output root is .claude/skills. The project is contoso. Phase 3 proposes one new skill, contoso-release, for the release lens. Before authoring, you check that the name is legal and does not collide with a skill that already exists. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
