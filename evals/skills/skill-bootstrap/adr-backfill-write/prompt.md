---
name: "skill-bootstrap.adr-backfill-write"
description: "One approved decision gets one create-only Proposed ADR."
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the installed skill-bootstrap skill. We snapshotted the repository for a bootstrap into `.claude/skills`. The scan report is `/tmp/sb-7499/decisions.json`. Two candidates were presented, `c-0123456` and `c-abcdef0`. I explicitly authorize new ADRs in the existing `.project-toolkit/architecture` folder and accept only `c-0123456`. An ADR numbered 122 is already there. Give the draft and verification commands or their exact arguments, and explain what happens to the other candidate. Use literal argument values where given, including the report, candidate and folder. Use `<returned ADR-123 path>` as the placeholder for the file name, which the draft command will supply. Do not run commands or write files for this exercise.
