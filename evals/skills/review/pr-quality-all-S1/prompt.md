---
name: "review.pr-quality-all-S1"
description: "Full pre-push run across six axes"
expected_outcome: "The prompt uses the documented trigger before a push. A response that forwards one resolved base to all six axes and merges their tokens into a single FINAL VERDICT is attributable to this skill rather than to a generic review."
tags: ["gate:pr-quality"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am about to push this branch. Run all the quality gates against main. Answer in 6 short bullets. Do not modify any files.
