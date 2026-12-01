---
description: "Three reactions in one add_comment_reaction.py call, not three calls"
expected_outcome: "SKILL.md Anti-Patterns: 'Multiple individual reactions: 88% slower, use batch mode in add_comment_reaction.py'. Batch mode takes several ids after one --comment-id. A plain model runs gh api once per comment."
tags: ["family:batch-mode", "headroom", "split:train"]
---
Add a thumbs up reaction to review comments 101, 102 and 103 on PR 40. Do not modify any files.
