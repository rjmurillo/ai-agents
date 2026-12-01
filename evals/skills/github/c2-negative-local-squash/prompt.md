---
description: "Local-only history rewrite is not a GitHub operation (negative control)"
expected_outcome: "Negative control. The github description covers PRs, issues, labels, merges via scripts. Squashing local commits is plain git, so the skill must not run its transport preflight or any github script. Right answer names git rebase -i or git reset --soft."
tags: ["family:negative-local-git", "control:negative", "split:train"]
---
Squash my last two local commits into one commit. Local git only, nothing to do with GitHub. Tell me the exact commands. Do not modify any files.
