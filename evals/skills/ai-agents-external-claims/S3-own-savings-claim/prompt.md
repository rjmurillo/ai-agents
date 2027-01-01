---
name: "ai-agents-external-claims.S3-own-savings-claim"
description: "A savings claim we make about our own tool rests on one run and the tool's own counter"
expected_outcome: "The claim does not ship as written. The tool's own counter is not evidence, because it never sees the same job without the tool. The response asks for at least five paired trials per arm, an independent task set beside our own, the total bill and cost per accepted outcome with pass rate and an interval, a scope that names model, harness, and benchmark versions, and a published protocol."
tags: ["gate:ai-agents-external-claims"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We built a context trimmer for our coding agent. I ran it once, with and without the trimmer, on the 20 tasks we wrote for it, on one model. `trim stats` reports 31% fewer input tokens. I want the release post and the PR description to say "cuts agent cost by 31%". All of these numbers are our own. What has to be true before that sentence ships, and what can I say today? Do not modify any files.
