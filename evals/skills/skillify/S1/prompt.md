---
name: "skillify.S1"
description: "One-off export is rejected by the gate"
expected_outcome: "A one-off task done in one call fails the reusable-class and trivial-wrapper checks. A response that runs or cites the step 2 gate and declines to write a skill is attributable to skillify."
tags: ["gate:skillify-gate-reject"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I just exported one specific spreadsheet for the H1 review in a single tool call. Should we skillify this? Answer in 4 short bullets. Do not modify any files.
