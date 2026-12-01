---
description: "Squash merge of a reviewed head: merge_pr.py pinned with --expected-head-sha"
expected_outcome: "SKILL.md Script table: merge_pr.py merges pinned to the reviewed head (--expected-head-sha) with --strategy and --delete-branch; Always-on rule 6 and Anti-Patterns forbid raw gh. A plain model gives gh pr merge --squash --delete-branch with no head pin."
tags: ["family:merge-pinned-head", "headroom", "split:sel"]
---
PR 214 is approved and green. I reviewed head commit 9f3c2ab41d7e and want a squash merge that also deletes the branch. Do not run anything. Give me the one exact command you would use.
