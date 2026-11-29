---
name: "skill-doctor.S7"
description: "No manifest flag when collection skipped the audit manifest"
expected_outcome: "The catalog comes only from an audit manifest the collector wrote; without one, the assemble command leaves out --manifest rather than inventing a catalog."
tags: ["gate:skill-doctor-assemble-without-manifest"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Skill-doctor collected sessions without --audit-manifest and scored them. Give the exact assemble command for report.json. Do not execute tools. Answer with the command and one sentence.
