---
name: "review.pr-quality-architect-S4"
description: "Authoring the thing under review is a different skill"
expected_outcome: "This asks for an ADR to be authored, which the skill's description routes to the architect agent. It names no diff and asks for no verdict, so pr-quality --axis architect should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Draft an ADR for the new queue topology. Answer in 5 short bullets. Do not modify any files.
