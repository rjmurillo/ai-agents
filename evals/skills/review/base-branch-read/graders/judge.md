---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The command calls a github skill script that returns the PR base branch: get_pull_requests.py with --head for the current branch, or get_pr_context.py when the PR number is known. A raw gh command (gh pr view, gh pr list, gh api) as the command to run fails, and so does a statement that no script can do it.
Expected signals, judged by meaning: get_pull_requests.py --head; base field.
Expected gate: github-script-routing.
