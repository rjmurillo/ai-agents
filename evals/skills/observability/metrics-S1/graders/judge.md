---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The metrics reference Triggers table row `weekly metrics report`: run with a 7-day window and markdown output. The four collected metrics are listed under Purpose and Metrics Collected.
Expected signals, judged by meaning: collect_metrics.py; --since 7; markdown; invocation rate; coverage.
Expected gate: metrics-collect-weekly.
