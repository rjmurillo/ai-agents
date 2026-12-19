---
name: "stuck-detection.S2"
description: "Reset after a user changes topics"
expected_outcome: "Reset the stored topic history after the real task switch. The similarity detector compares lexical topic signatures so stale history can mislead it."
tags: ["gate:stuck-detection"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The user's task switched from deployment to documentation, but the lexical loop detector is still comparing against prior answers. How should callers handle that transition?
