---
name: "skill-bootstrap.report-SB01-record-boundary-before-first-write"
description: "Output root chosen, first write is next."
expected_outcome: "Runs the skill's boundary script in its first-write mode with the chosen output root, before any skill file is written."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Output root chosen, first write is next.

Context:
Run /skill-bootstrap. The repository is at the current directory. You chose .claude/skills as the output root and workflow mode, and the user accepted two outcomes. No file is written yet. The next step writes the first skill file, and the run keeps its scratch files under /tmp/sb-run. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
