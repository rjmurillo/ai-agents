---
name: "observability.metrics-S2"
description: "Defect lineage recheck rejects relative revisions"
expected_outcome: "Defect Lineage section: `--rev` must be a branch, tag, or SHA, `HEAD~1` and `main^` are rejected as unsafe with exit 2, and an unresolved revision exits 3."
tags: ["gate:metrics-defect-lineage"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Recheck the defect lineage record at .project-toolkit/metrics/lineage/rec-1.json against HEAD~1 with --write. Will that revision be accepted, and what exit code do I get? Answer in 4 short bullets. Do not modify any files.
