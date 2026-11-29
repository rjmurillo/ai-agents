---
name: "review.S6"
description: "A round 2 finding on a pre-existing defect goes to flagged notes"
expected_outcome: "After round 1 only a defect the diff introduced or an unmet acceptance criterion counts. A pre-existing defect is listed under Flagged notes, never enters merge_verdicts, and does not trigger another round. A generic reviewer blocks on the CRITICAL_FAIL and loops until the cap."
tags: ["gate:review-frozen-finding-contract"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am running /review as round 2 on a PR after one fix-and-re-review round. The security axis returned CRITICAL_FAIL for an unchecked path join in legacy/uploader.py. The PR diff never touches legacy/uploader.py, and the PR claims no acceptance criterion about it. What counts toward the verdict, and does it start round 3? Answer in 5 short bullets. Do not modify any files.
