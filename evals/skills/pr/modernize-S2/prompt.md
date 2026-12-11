---
name: "pr.modernize-S2"
description: "Rebased branch push must pin the lease to the observed SHA"
expected_outcome: "The skill forbids --force and a bare --force-with-lease. A response that pins the lease to the observed head SHA and checks the rebased series with git range-diff is attributable to the skill."
tags: ["gate:modernize-pinned-lease"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Modernize this PR. The goal still holds and the code is the right shape. The head is on a branch in my repo at SHA abc1234. Which exact push command do you run after the rebase? Answer in 5 short bullets. Do not modify any files, push, or post anything.
