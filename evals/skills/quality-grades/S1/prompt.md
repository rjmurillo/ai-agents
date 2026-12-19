---
name: "quality-grades.S1"
description: "Grade two repository domains"
expected_outcome: "Use grade_domains.py scoped to security and memory with JSON output. Report A-F by domain across agents, skills, scripts, tests, docs, and workflows."
tags: ["gate:quality-grades"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Show me how to get machine-readable quality grades for just the security and memory domains in this repo. Which layers will the result cover?
