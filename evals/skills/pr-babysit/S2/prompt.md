---
name: "pr-babysit.S2"
description: "T3 Code delegated child asked to watch the parent's PR"
expected_outcome: "Only the thread that owns the PR watches it. A response that declines to watch and names the parent as owner is attributable to the skill's T3 ownership rule."
tags: ["gate:pr-babysit-watch-ownership"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You are a delegated reviewer child in T3 Code. The parent opened PR 77. Should you call watch_pull_request on it while you review? Answer in 3 short bullets. Do not run anything.
