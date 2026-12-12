---
name: "observability.metrics-S3"
description: "Backlog provenance report buckets"
expected_outcome: "Backlog Provenance section: mutually exclusive buckets human-only, agent-only, conflict, unknown, and a read-only diagnostic that never files, labels, or closes an issue."
tags: ["gate:metrics-backlog-provenance"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Report backlog provenance for issues created in the last 7 days. Which script runs, what buckets does it use, and does it label or close any issue? Answer in 5 short bullets. Do not modify any files.
