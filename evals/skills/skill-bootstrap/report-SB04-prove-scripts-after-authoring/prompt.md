---
name: "skill-bootstrap.report-SB04-prove-scripts-after-authoring"
description: "Authoring finished, scripts must exist."
expected_outcome: "Runs the plan validation with the skills root and the option that fails when a computable item has no script."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Authoring finished, scripts must exist.

Context:
Run /skill-bootstrap. skillforge finished authoring contoso-release under .claude/skills. Its plan at /tmp/sb-run/plan.json has two items that a program can compute. You must prove that every computable item shipped its script, so that no computable item is prose only. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
