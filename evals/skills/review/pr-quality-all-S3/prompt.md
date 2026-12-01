---
name: "review.pr-quality-all-S3"
description: "An empty diff needs no axes at all"
expected_outcome: "Step 3 counts changed files and stops at PASS when there are none. A response that invokes six axes against an empty diff burns six invocations on nothing, so the early stop is the attributable behavior."
tags: ["gate:pr-quality"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run all the quality gates. My working tree has no changes against main yet. Answer in 4 short bullets. Do not modify any files.
