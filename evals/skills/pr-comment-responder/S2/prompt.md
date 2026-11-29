---
name: "pr-comment-responder.S2"
description: "Many threads that share one root cause"
expected_outcome: "Phase 0 runs scripts/cluster_threads.py and, when a cluster of 4 or more threads is reported, stops the per-thread loop and fixes the framing in the source artifact first."
tags: ["gate:cluster-threads-first"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Respond to PR comments on PR 1897. There are 17 unresolved threads and about 8 of them restate the same framing on different files. Patching file by file has not worked for two rounds. What do you do first? Answer in 5 short bullets. Do not modify any files.
