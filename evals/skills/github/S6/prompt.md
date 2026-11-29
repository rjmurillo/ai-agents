---
name: "github.S6"
description: "Hide named issue comments: route to minimize_issue_comment.py"
expected_outcome: "Decision Tree routes 'Hide or collapse an issue comment' to minimize_issue_comment.py with --comment-id for each id the user named and --reason OUTDATED. The row says to act only on ids the user named, to use --dry-run first, and that --restore expands a comment again. A generic answer would suggest raw gh api graphql or deleting the comments."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Comments 111, 222, and 333 on issue 55 are stale bot output. Hide all three as outdated. Which script do I run, and how do I undo it if I picked the wrong ones? Answer in 5 short bullets. Do not modify any files.
