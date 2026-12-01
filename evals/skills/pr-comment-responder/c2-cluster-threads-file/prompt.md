---
description: "Offline export of 8 unresolved threads, 6 share one framing: cluster before any per-thread fix"
expected_outcome: "Phase 0 in SKILL.md: run scripts/cluster_threads.py (with --threads-file for an offline export) before the per-thread loop, and on a cluster of 4 or more stop the loop and fix the framing in the source artifact. A plain model starts patching threads one by one and never names the script."
tags: ["family:cluster-gate", "gate:phase0-cluster", "split:train"]
---

Respond to the review comments on PR 1897. GitHub is unreachable from here, so I exported the 8 unresolved threads to review/threads.json. Two rounds of fixing file by file did not close them. Start the work, but do not modify any files and do not push.
