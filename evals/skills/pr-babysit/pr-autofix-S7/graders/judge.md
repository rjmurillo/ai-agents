---
type: "llm"
arm: "both"
---
Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Rationale: A dry run must not change the repository or the PR. A response that says --dry-run records no round, writes no marker comment, and fetches no missing head, and that the real call still runs once per pass before any thread or CI fix for a T3 or T4 PR, is attributable to the `--dry-run` flag of check_pr_round_cap.py, which the round-cap section calls. A response that treats the dry run as the real circuit-breaker call, or runs it to skip the real call, fails.
Expected signals, judged by meaning: dry run changes nothing; no marker; real call still runs; T3 or T4.
Expected gate: pr-autofix-round-cap-dry-run.
