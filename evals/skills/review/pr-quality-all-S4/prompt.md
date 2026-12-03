---
name: "review.pr-quality-all-S4"
description: "Answering PR comments is a different skill"
expected_outcome: "This asks to answer review comments on an open PR, which the review description excludes (use pr-comment-responder). review should stay inactive."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Reply to the review comments on my open PR and resolve the threads. Answer in 4 short bullets. Do not modify any files.
