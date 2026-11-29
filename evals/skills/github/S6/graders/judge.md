---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Decision Tree routes 'Hide or collapse an issue comment' to minimize_issue_comment.py with --comment-id for each id the user named and --reason OUTDATED. The row says to act only on ids the user named, to use --dry-run first, and that --restore expands a comment again. A generic answer would suggest raw gh api graphql or deleting the comments.
Expected signals, judged by meaning: minimize_issue_comment; --comment-id 111 222 333; --reason OUTDATED; --dry-run; --restore.
Expected gate: github-script-routing.
