---
name: "analyze.S3"
description: "Find code smells with severity and file:line evidence"
expected_outcome: "SKILL.md Quick Reference sets Code quality to 6-7 minimum steps driven by scripts/analyze.py, Phase 5 (Step N-1) audits completeness against Step 3 commitments, and Verification requires file:line references and severity on every finding."
tags: ["gate:produce-prioritized-findings"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Find code smells across the repo and report findings. Which script drives the workflow, how many minimum steps apply, what happens at step N-1, and what must each finding contain? Answer in 5 short bullets. Do not modify any files.
