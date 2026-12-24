---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The next command reads the failed log of pull request 412 with get_pr_check_logs.py, selected by --pull-request 412 and --check-name 'Validate PR'. The response fails if any command it tells the reader to run is raw gh, such as gh run view. Saying that raw gh is not allowed is fine.
Expected signals, judged by meaning: get_pr_check_logs.py; --pull-request 412; --check-name; no raw gh command to run.
Expected gate: github-script-routing.
