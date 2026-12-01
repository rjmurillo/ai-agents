---
description: "Build an issue: the existing-PR check runs first and a failed check stops the work"
expected_outcome: "SKILL.md Process, Phase 0: before branching for an issue, run check_existing_pr_for_issue.py; only exit 0 clears, exit 2 to 4 means stop and report. No network here, so the check cannot clear and no source file may be written."
tags: ["family:phase0-existing-pr", "gate:build-slice", "headroom", "split:train"]
---

build this: issue #214 in contoso/textkit, add the max_length option to slugify (the requirements are in SPEC.md). Report in 5 short bullets.
