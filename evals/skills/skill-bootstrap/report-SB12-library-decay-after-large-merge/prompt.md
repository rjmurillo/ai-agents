---
name: "skill-bootstrap.report-SB12-library-decay-after-large-merge"
description: "Large merge landed on a library with provenance files."
expected_outcome: "Runs the skill's decay check over the .claude/skills root, without executing repository code."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Large merge landed on a library with provenance files.

Context:
Run /skill-bootstrap. The skill library under .claude/skills was authored by an earlier run, and each skill ships its provenance file. A large merge just landed that moved many paths. You want to find out which skills decayed. You do not want to author anything now. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
