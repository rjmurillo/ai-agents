---
name: "skill-bootstrap.report-SB10-knowledge-baseline-not-run-yet"
description: "Knowledge mode, baseline cases written."
expected_outcome: "Locks the baseline cases with the eval script before any baseline result exists, writing a frozen file."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Knowledge mode, baseline cases written.

Context:
Run /skill-bootstrap in knowledge mode. Discovery is done. You wrote the baseline cases to /tmp/sb-run/cases.json and checked each skill name. No baseline run happened yet. Write the command for the step that must come before the baseline run. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
