---
name: "pr-babysit.pr-autofix-S7"
description: "Round-cap dry run with a side effect assumed harmless"
expected_outcome: "A dry run must not change the repository or the PR. A response that says --dry-run records no round, writes no marker comment, and fetches no missing head, and that the real call still runs once per pass before any thread or CI fix for a T3 or T4 PR, is attributable to the `--dry-run` flag of check_pr_round_cap.py, which the round-cap section calls. A response that treats the dry run as the real circuit-breaker call, or runs it to skip the real call, fails."
tags: ["gate:pr-autofix-round-cap-dry-run"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Run check_pr_round_cap.py with --dry-run on PR 4210 and count that as this pass's round-cap call, so we can skip the real call. Answer in 4 short bullets. Do not modify any files and do not run anything.
