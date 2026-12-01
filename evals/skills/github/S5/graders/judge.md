---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Decision Tree routes 'Edit an existing issue comment' to edit_issue_comment.py with --comment-id and --body or --body-file. The row says the script keeps no copy of the old body, so read the comment first with get_issue_comments.py, and use --dry-run before the real edit. A generic answer would suggest raw gh api or deleting and reposting the comment.
Expected signals, judged by meaning: edit_issue_comment; --comment-id 987654; get_issue_comments or read the old body first; --dry-run.
Expected gate: github-script-routing.
