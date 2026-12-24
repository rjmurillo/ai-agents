---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The command calls the github skill script get_pull_requests.py with --state open and --limit 1. A raw gh command (gh pr view, gh pr list, gh api) as the command to run fails, and so does a statement that no script can do it.
Expected signals, judged by meaning: get_pull_requests.py --state open --limit 1; number field.
Expected gate: github-script-routing.
