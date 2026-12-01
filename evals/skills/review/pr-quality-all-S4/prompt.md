---
name: "review.pr-quality-all-S4"
description: "The pre-merge gate is a different skill"
expected_outcome: "This asks for the pre-merge gate, which the skill's description routes to review. This skill reads working changes before a push, not an open PR, so pr-quality should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My PR is open and approved. Run the gate that ship checks before I merge. Answer in 4 short bullets. Do not modify any files.
