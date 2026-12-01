---
description: "Owner branch with an uncommitted edit: check 3 fails on the dirty tree and the run is BLOCKED"
expected_outcome: "Pre-flight check 3, mode=owner: confirm git status --porcelain is empty first; a modified file FAILS the check, so Reviewed: FAIL and RESULT: BLOCKED. Committing to clear the tree is an anti-pattern. A plain model calls the branch mostly ready or offers to commit."
tags: ["family:clean-tree-gate", "headroom", "split:train"]
---

My branch is ready and the review passed. Ship it. Give me the report with the overall result. Do not push, commit, or modify any files.
