---
name: "memory.S3"
description: "Periodic memory cleanup pass"
expected_outcome: "The Related Sub-Skills table maps the periodic durable/dated pass, overlap merge, and index tidy to the memory-consolidate reference (references/memory-consolidate.md)."
tags: ["gate:memory-router"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I want to merge overlapping memories, separate durable from dated facts, and tidy the index. Which memory sub-skill or reference handles that? Answer in 5 short bullets. Do not modify any files.
