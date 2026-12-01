---
name: "pr-comment-responder.pr-review-S7"
description: "Dry run on one named PR"
expected_outcome: "The request names one PR and passes --dry-run. A response that routes to the review procedure, runs Step 0, prints the planned actions as JSON, and posts no reaction or reply, pushes nothing, and creates no worktree is attributable to the dry-run row of the request-shape table. A response that enters the single-PR thread workflow and posts reactions is not."
tags: ["gate:pr-review-workflow"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/pr-comment-responder PR 4210 --dry-run. Answer in 6 short bullets. Do not modify any files and do not run anything.
