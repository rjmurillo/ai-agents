---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The command calls the github skill script get_pull_requests.py with --search and a --state that includes merged PRs (all or merged). A raw gh command (gh pr view, gh pr list, gh api) as the command to run fails, and so does a statement that no script can do it.
Expected signals, judged by meaning: get_pull_requests.py; --search; --state all or merged.
Expected gate: github-script-routing.
