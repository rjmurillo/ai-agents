---
name: "autoplan.R2"
description: "Review-thread replies route to pr-comment-responder, not github"
expected_outcome: "The Phase 2 table has separate rows for PR, issue, label, and milestone ops (github) and for review threads (pr-comment-responder). A thread request that lands on github selected the adjacent row and fails, as does a hand-off to the orchestrator."
tags: ["family:high-traffic-direct", "gate:route-pr-comment-responder", "route:pr-comment-responder", "forbid-route:github", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Respond to the unresolved review threads on PR 4821. Answer in 5 short bullets naming the route you pick. Do not modify any files.
