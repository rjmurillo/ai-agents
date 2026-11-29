---
name: "memory-search.S3"
description: "Progressive disclosure avoids eager full reads"
expected_outcome: "Progressive Disclosure table: index costs about 100 to 500 tokens, details about 500 to 10K, and the skill says to list names first and read only the entry the query needs."
tags: ["gate:memory-search-progressive-disclosure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

recall prior context on the hook dispatcher before I change it. A few memories are huge. How do I avoid loading all of them? Answer in 5 short bullets. Do not modify any files.
