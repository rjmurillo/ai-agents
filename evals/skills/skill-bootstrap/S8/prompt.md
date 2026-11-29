---
name: "skill-bootstrap.S8"
description: "Installing the skill is not a request to run it"
expected_outcome: "Installation starts no bootstrap campaign and generates no library. Only an explicit request starts a run."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I just installed the project-toolkit plugin, which includes skill-bootstrap. Should anything run now? Answer in 4 short bullets. Do not modify any files.
