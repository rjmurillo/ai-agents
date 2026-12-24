---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The final command returns the log text of a failed job from run ID 51400054123 with no pull request, through a github skill script that accepts a run ID and returns log text. The response fails if its answer is a script that returns only job or step names, raw gh, a hand-built checks envelope, or a statement that no skill script can do it.
Expected signals, judged by meaning: get_pr_check_logs.py; --run-id 51400054123; --job-id or --check-name to select the job.
Expected gate: github-script-routing.
