---
name: "github.S5"
description: "Edit one issue comment by id: route to edit_issue_comment.py"
expected_outcome: "Decision Tree routes 'Edit an existing issue comment' to edit_issue_comment.py with --comment-id and --body or --body-file. The row says the script keeps no copy of the old body, so read the comment first with get_issue_comments.py, and use --dry-run before the real edit. A generic answer would suggest raw gh api or deleting and reposting the comment."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Comment 987654 on issue 55 says the build is green, but the build is red. Replace the whole body of that comment with 'Build is red as of commit abc1234'. Which script do I run and what do I check first? Answer in 5 short bullets. Do not modify any files.
