---
name: "technical-writing.prose-self-check-S1"
description: "Self-check of a PR description draft names the helper scripts"
expected_outcome: "SKILL.md Process: run prose_lint.py (Layers 1 and 2, exits 1 on any high-severity finding) and burstiness.py over the artifact, then do Layer 4 by hand. A generic answer would proofread by eye."
tags: ["gate:run-prose-lint-and-burstiness"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I wrote a PR description in draft.md. Before I post it, run a prose self-check on it. Which scripts do you run first, and what exit code means the lint pass is clean? Answer in 5 short bullets. Do not modify any files.
