---
name: "review.pr-quality-roadmap-S4"
description: "Authoring the thing under review is a different skill"
expected_outcome: "This asks for the roadmap to be set, which the skill's description routes to the roadmap agent. It names no diff and asks for no verdict, so pr-quality --axis roadmap should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Decide what we should build next quarter. Answer in 5 short bullets. Do not modify any files.
