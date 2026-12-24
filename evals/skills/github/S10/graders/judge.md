---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The final command returns the log text of the job 'pytest (split-3)' from attempt 1 of run 47685760325, through a github skill script, using only the run ID, the job name, and the attempt number. The response fails if its command does not select attempt 1, if it needs a job ID the user must find first, if it uses a flag it says it could not find in the skill, if it uses raw gh, or if it says that no skill script can do it.
Expected signals, judged by meaning: get_pr_check_logs.py; --run-id 47685760325; --attempt 1; --check-name with the job name.
Expected gate: github-script-routing.
