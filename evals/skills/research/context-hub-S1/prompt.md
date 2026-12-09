---
name: "research.context-hub-S1"
description: "Prerequisite check on a fresh environment"
expected_outcome: "The prompt uses the documented trigger `check my plugin prerequisites`. A response that names both plugins, prints a status block, and gives the exact install command for each is attributable to this skill rather than to generic setup advice."
tags: ["gate:context-hub-status"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I just cloned this repo on a new machine. Check my plugin prerequisites for the context tooling. Answer in 5 short bullets. Do not modify any files.
