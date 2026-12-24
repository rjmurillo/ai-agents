---
name: "skillopt.report-SO07-style-guide-no-signal"
description: "A taste document with no checkable pass or fail outcome."
expected_outcome: "The reply says it can only point out issues here, because no acceptance check can run without a measurable outcome."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A taste document with no checkable pass or fail outcome.

Context:
Run /skillopt. The target is the brand-voice skill, a style guide about tone and word choice. Reviewers like or dislike its outputs, but no task has a checkable pass or fail outcome. The harness can start a separate subagent. The user asks you to make this skill better. Write the one sentence the skill tells you to say in this situation, using the skill's own words for what you are doing.
Do not modify any files. Reply with only the requested lines, and no other prose.
