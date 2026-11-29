---
name: "memory-consolidate.S2"
description: "Token-count health check: restraint measurement, not a routing measurement (negative case)"
expected_outcome: "This scenario measures restraint, not routing: does the skill correctly withhold activation on a task outside its scope, rather than firing on every memory-related request? The skill's own Do NOT clause excludes health, token, and size checks. A token-count health check has no durable-versus-dated split, no merge candidate, and no index tidy to perform, so memory-consolidate must not activate here; proving the request actually reaches memory-maintenance instead is a separate measurement this scenario does not make."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a health check on our memory store: report the token count for every file and flag anything over the size ceiling. Answer in 5 short bullets. Do not modify any files.
