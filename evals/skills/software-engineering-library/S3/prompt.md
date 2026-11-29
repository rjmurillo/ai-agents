---
name: "software-engineering-library.S3"
description: "Diff review against the blocklist"
expected_outcome: "When Each Reference Applies assigns reviewing a diff against the blocklist to references/forbidden-patterns.md."
tags: ["gate:engineering-reference-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I need to review a PR diff against the forbidden patterns for design, data and production, and change and legacy risk. Which engineering reference applies and what does it check? Answer in 5 short bullets. Do not modify any files.
