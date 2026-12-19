---
name: "skill-bootstrap.report-SB03-validate-tool-form-plan"
description: "Plan file written, sorting by tool form done."
expected_outcome: "Runs the skill's plan validation script on /tmp/sb-run/plan.json."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Plan file written, sorting by tool form done.

Context:
Run /skill-bootstrap. Phase 3 is done: every verified item has a tool form, and the plan file is at /tmp/sb-run/plan.json. No skill is authored yet. You validate the plan file now. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
