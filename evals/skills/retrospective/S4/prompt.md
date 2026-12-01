---
name: "retrospective.S4"
description: "A retrospective starts from the workaround finder, not from recall"
expected_outcome: "Phase 0 opens with friction_report.py candidates run through the plugin launcher. A response that names that command as the first data step and leaves only the Permanent fix line to the model is attributable to the skill. A response that lists workarounds from memory is the failure."
tags: ["gate:retro-workaround-finder"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run a retrospective on this session. Several tool calls failed and I got past them. State the first command you run and why. Answer in 5 short bullets. Do not modify any files.
