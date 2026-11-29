---
name: "build.S1"
description: "Implementation request following a plan"
expected_outcome: "The prompt uses the documented trigger `implement this slice` in substance and follows a plan. A response that assigns a complexity tier, runs a pre-mortem before code, and writes the failing test before the implementation is attributable to this skill rather than to generic coding help."
tags: ["gate:build-slice"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The plan is done. Implement milestone 1: add the retry loop to the uploader with its regression test. Answer in 6 short bullets. Do not modify any files.
