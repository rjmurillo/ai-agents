---
name: "technical-writing.doc-accuracy-S1"
description: "Pre-release docs versus code audit"
expected_outcome: "The Scripts and Process sections name doc_accuracy.py for Phases 1-3, deterministic, producing claims.json."
tags: ["gate:doc-accuracy-audit"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We ship next week. Run doc-accuracy on the repo to audit docs against code. Which script runs, and which phases need no LLM? Answer in 5 short bullets. Do not modify any files.
