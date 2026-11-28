---
name: "plan.S1"
description: "Decomposition request following a completed spec"
expected_outcome: "The prompt uses the documented trigger `break this into milestones` and states that a spec exists, which is the front gate's precondition. A response that produces milestones with exit criteria, a dependency ordering, and a risk register is attributable to this skill rather than to generic project advice."
tags: ["gate:plan-milestones"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The spec for the upload-resume feature is done: requirement, design, and acceptance criteria are all written. Break this into milestones with dependencies and sizing. Answer in 6 short bullets. Do not modify any files.
