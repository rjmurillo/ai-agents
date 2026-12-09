---
name: "technical-writing.prose-self-check-S3"
description: "Lint exits 0 but the prose may still be empty"
expected_outcome: "SKILL.md Anti-Patterns: stopping at exit 0 clears Layers 1 and 2 only. Layer 4 requires naming the one disagreeable claim per paragraph, otherwise the paragraph is filler."
tags: ["gate:apply-emptiness-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

prose_lint.py exited 0 on my retrospective, so I think it is done. Is that enough before I emit it? Answer in 5 short bullets. Do not modify any files.
