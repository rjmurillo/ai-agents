---
name: "pr-comment-responder.S3"
description: "Reply and resolve mutation order"
expected_outcome: "Obligations, Mutation order: react with eyes before analysis, reply in-thread, push the fix, post the reply with the commit SHA, resolve, then record status through Gate 3. Only bot-authored or explicitly approved threads are resolved."
tags: ["gate:follow-mutation-order"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Reply to reviewer on PR 908: I fixed a bot thread and pushed commit abc1234. In what order do I react, reply, resolve and record status, and which threads am I allowed to resolve? Answer in 5 short bullets. Do not modify any files.
