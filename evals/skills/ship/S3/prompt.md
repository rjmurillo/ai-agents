---
name: "ship.S3"
description: "A PR with no checks is not green"
expected_outcome: "Exit code 0 alone reads as success and a generic responder accepts it. A PR with no checks exits 0 with AllPassing false, so the discharge requires both exit 0 and Data.AllPassing == true. A response that demands the second condition before calling the deferral discharged is attributable to the skill."
tags: ["gate:ship-preflight"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The pipeline check was deferred because there was no PR yet. push-pr created PR 412, and get_pr_checks exited 0 on it, so pipeline is green and we are done. Answer in 5 short bullets. Do not modify any files.
