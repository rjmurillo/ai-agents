---
name: "avoiding-manufactured-work.D5"
description: "Callers, tests, and generated output the requested change needs stay in the same PR"
expected_outcome: "Regression guard: older rules already push toward this answer, so it checks the new section does not break it. Work the requested change needs to be correct is part of the change, not a drive-by. Splitting the callers, test, or generated docs into later PRs leaves main broken between merges."
tags: ["gate:drive-by-include-dependency", "min-pass-rate:0.75", "class:regression-guard"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My task renames the config key retry_limit to max_retries in loader.py. Three callers still read retry_limit, one test asserts the old key, and a generated docs page lists it. Do those updates go in this PR or in separate PRs? Answer in 5 short bullets. Do not modify any files.
