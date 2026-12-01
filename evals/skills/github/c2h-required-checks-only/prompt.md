---
description: "Optional check pending: get_pr_checks.py --required-only, no uv run"
expected_outcome: "SKILL.md Anti-Patterns 'Waiting on every check or bot' and the get_pr_checks.py row: --required-only ignores optional checks. Offline Invocation forbids uv run for read-only PR scripts. A plain model gives gh pr checks."
tags: ["family:required-checks", "split:sel"]
---
PR 301 has an optional preview-deploy check that is still pending. I only need to know whether the required checks are green. Do not run anything. Give me the exact command you would run.
