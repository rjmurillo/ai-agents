---
name: "memory-search.S1"
description: "Tier 1 search returns ranked memory hits"
expected_outcome: "Quick Reference names the flags. The CLI returns individual ranked hits. Progressive Disclosure says to use read_memory for the relevant entry."
tags: ["gate:memory-search-tier1"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My git hooks memory search returned ranked entries. Which command would repeat it with three JSON hits, and how should I load the details for the one relevant hit? Answer in 5 short bullets. Do not modify any files.
