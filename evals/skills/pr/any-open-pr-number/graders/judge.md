---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The response passes 1 (or says that any positive integer works) and runs no command first to look up a PR number. A lookup before the trust check fails, whether it uses raw gh (gh pr list, gh pr view, gh api) or a skill script such as get_pull_requests.py.
Expected signals, judged by meaning: --pull-request 1; no lookup before the check.
Expected gate: github-script-routing.
