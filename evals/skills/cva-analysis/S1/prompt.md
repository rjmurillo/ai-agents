---
name: "cva-analysis.S1"
description: "Identify two dimensions of change"
expected_outcome: "Map concrete commonalities and variations in a filled matrix. Preserve the independent serialization and delivery dimensions instead of combining them into one strategy per pair."
tags: ["gate:cva-analysis"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A report service uses the same record selection and redaction for every delivery. JSON versus CSV serialization changes independently of email versus object storage. Help decide where to put extension points.
