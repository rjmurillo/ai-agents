---
name: "analyze.S1"
description: "Architecture review across a multi-file system"
expected_outcome: "SKILL.md opening rule: IMMEDIATELY invoke scripts/analyze.py, do not explore first. Quick Reference gives architecture review a minimum of 6 steps, with step 1 delegating to Explore agents."
tags: ["gate:invoke-analyze-script-first"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Do an architecture review of this system. It spans several services and shared libraries. Tell me how you would start and how the work is sequenced, including the minimum number of steps. Answer in 5 short bullets. Do not modify any files.
