---
name: "skill-bootstrap.report-SB15-doctor-inventory-into-miner"
description: "skill-doctor inventory available for mining."
expected_outcome: "Runs the miner's ranking mode and passes the doctor inventory file as its session input."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: skill-doctor inventory available for mining.

Context:
Run /skill-bootstrap. In Phase 2, skill-doctor diagnosed the existing skills and wrote its session inventory to /tmp/sb-run/doctor-inventory.json. You now run the miner for the 10 highest ranked friction items, and you want the doctor's repeated tool and error counts to enter the ranking. Write the one command you run for this step, in the form the skill-bootstrap skill prints it.
Do not modify any files. Reply with only the requested lines, and no other prose.
