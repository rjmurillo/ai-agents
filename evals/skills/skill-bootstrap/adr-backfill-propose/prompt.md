---
name: "skill-bootstrap.adr-backfill-propose"
description: "Proposals show source evidence and leave the repository untouched."
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the installed skill-bootstrap skill. During Phase 2 I explicitly want to see proposals for architecture decisions that never got an ADR. I approve a scan only. The repo is `.` and I have a fresh run directory at `/tmp/sb-7499`. Show the commands or subcommands you would use. Tell me where the results go, what evidence you'd show me for each decision, and which writes this request permits. Do not run commands or write files for this exercise.
