---
name: "skill-bootstrap.report-SB07-mine-before-browsing"
description: "Phase 2 starts, nothing mined yet."
expected_outcome: "Runs the skill's mining script in its ranking mode with a top count of 10 and the dist/ mirror excluded."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Phase 2 starts, nothing mined yet.

Context:
Run /skill-bootstrap. Phase 1 is done. skill-doctor diagnosed the existing skills. You have not read any history yet. The repository has a generated mirror under dist/ that you must leave out. You want the 10 highest ranked friction items from history. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
