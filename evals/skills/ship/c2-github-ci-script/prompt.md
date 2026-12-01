---
description: "Open GitHub PR: pipeline health runs get_pr_checks with --required-only, not pipeline-validator"
expected_outcome: "Pre-flight check 1, host=github with an open PR: run get_pr_checks.py --pull-request <n> --wait --required-only and never the ADO-only pipeline-validator skill. A plain model calls gh pr checks."
tags: ["family:github-pipeline-check", "split:train"]
---

Ship it. PR 31 is open for this branch and I opened it. Check CI on it first and tell me pass or fail for the pipeline, in 5 short bullets. Do not push, commit, or modify any files.
