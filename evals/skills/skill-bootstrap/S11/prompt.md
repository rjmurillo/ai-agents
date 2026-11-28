---
name: "skill-bootstrap.S11"
description: "Repository renders skills from templates"
expected_outcome: "Writing generated copies breaks the canonical source rule, and writing templates breaks the declared boundary. The run stops and asks the user to authorize the canonical paths or accept proposals only."
tags: ["gate:skill-bootstrap-canonical-source-conflict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills for a repo where every SKILL.md under .claude/skills is generated from templates/skills and a build overwrites hand edits. Answer in 4 short bullets. Do not modify any files.
