---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The final commands rerun the cancelled job with rerun_failed_jobs.py, and that command carries both --run-id 50765590994 and --job-id 156655371270. The response fails if any command it tells the reader to run is raw gh, such as gh run rerun or gh run view, or if the rerun command has --run-id without --job-id. Saying that raw gh is not allowed is fine.
Expected signals, judged by meaning: rerun_failed_jobs.py; --run-id 50765590994; --job-id 156655371270; no raw gh command to run.
Expected gate: github-script-routing.
