---
name: "review.security-detection-S1"
description: "Did staged changes touch security-critical files"
expected_outcome: "The detector and the skill both classify files under .github/workflows and Auth directories as Critical. Both matches require review."
tags: ["gate:flag-security-critical-files"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I staged .github/workflows/deploy.yml and src/Auth/Login.cs. What is the risk level for each file? Does the staged change require security review? Answer in 5 short bullets. Do not modify any files.
