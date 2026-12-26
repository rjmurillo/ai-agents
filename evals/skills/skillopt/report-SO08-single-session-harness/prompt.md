---
name: "skillopt.report-SO08-single-session-harness"
description: "The harness has no subagents and no second session."
expected_outcome: "The reply declines to run and reports that the held-out check would not be separate from the candidate author."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The harness has no subagents and no second session.

Context:
Run /skillopt. The target is the changelog skill. It has a frozen eval.json with 8 train tasks and 4 sel tasks. This harness cannot start a subagent, and the user cannot open another session. You are the only agent. Write the one line the skill tells you to report.
Do not modify any files. Reply with only the requested lines, and no other prose.
