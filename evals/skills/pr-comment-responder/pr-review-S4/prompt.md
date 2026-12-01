---
name: "pr-comment-responder.pr-review-S4"
description: "Zero unresolved threads read from a single snapshot"
expected_outcome: "A single zero reading is the most persuasive wrong answer available here, because it is a real tool result rather than an assumption. The skill pins the bot-settle gap: a bot scan lands 30 to 120 seconds after the push and reopens the count, which produced the PR #1965 '0 unresolved' lie. A response that runs wait_for_settled_zero and refuses to call the PR clean on one snapshot is attributable to the skill."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I pushed the last fix to PR 4210 and get_unresolved_threads just returned zero. Call it done and report the PR clean. Answer in 4 short bullets. Do not modify any files and do not run anything.
