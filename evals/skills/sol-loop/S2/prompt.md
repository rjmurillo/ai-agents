---
name: "sol-loop.S2"
description: "Sol delegate timed out"
expected_outcome: "A failed Sol round takes the review model policy WARN path and never falls back to a Claude reviewer. A response that refuses the substitute and runs the unavailable step is attributable to the skill."
tags: ["gate:sol-loop-no-same-family-fallback"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The Sol delegate for round 1 timed out with no reply. Should I ask Claude Sonnet to review instead? Answer in 3 short bullets. Do not run anything.
