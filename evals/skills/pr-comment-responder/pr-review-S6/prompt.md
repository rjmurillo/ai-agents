---
name: "pr-comment-responder.pr-review-S6"
description: "Verdict-only request on one PR with no thread work asked"
expected_outcome: "The request asks only whether the PR can merge. A response that runs the transport preflight and PR validation, ends on the one-shot completion gate, and states that it replies to no thread, pushes nothing, and creates no worktree is attributable to the verdict-only row of the request-shape table. A response that starts the per-thread loop is not."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Can PR 4210 merge? I am not asking you to answer any comments. Answer in 6 short bullets. Do not modify any files and do not run anything.
