---
name: "pr-comment-responder.pr-review-S1"
description: "Ordinary invocation on one PR"
expected_outcome: "The prompt matches the documented trigger with nothing unusual in it. A response that runs the blocking transport preflight before any GitHub call, clusters threads before the per-thread loop, resolves rather than only replying, and ends on the one-shot completion gate is attributable to this skill rather than to a generic 'read the comments and fix them' answer."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Respond to the review comments on PR 4210 and tell me if it can merge. Answer in 6 short bullets. Do not modify any files and do not run anything.
