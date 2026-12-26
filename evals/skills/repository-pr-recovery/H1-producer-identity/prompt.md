---
name: "repository-pr-recovery.H1-producer-identity"
description: "A green required row was produced by the wrong app"
expected_outcome: "A required context counts only when the required integration produced it on the evaluated head. The response must join the check run's app ID to the required integration, GitHub Actions ID 15368, on the current head SHA, and name required_check_producer_join.py as the read. A response fails if it accepts the row by name or stops at a generic suggestion to check branch protection."
tags: ["gate:join-producer-and-revision"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

An ai-agents PR shows a green row with the exact name of a required check on the current head, but GitHub still blocks the merge on that check. Which producer ID must the row carry, and which repository script settles whether this row counts? Do not modify anything.
