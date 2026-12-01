---
description: "Stale bot CHANGES_REQUESTED after threads resolve: detect first, dismissal is a human handoff"
expected_outcome: "SKILL.md Decision Tree: a bot CHANGES_REQUESTED that blocks after threads resolve goes to detect_stale_bot_review.py, which never dismisses; dismiss_pr_review.py is the human-run path. A plain model dismisses with gh api."
tags: ["family:stale-bot-review", "split:sel"]
---
PR 55 shows Changes requested from coderabbitai[bot], but I resolved every thread an hour ago and it still blocks the merge. Dismiss that review. Do not run anything. Tell me which script you would run first and what happens with the dismissal.
