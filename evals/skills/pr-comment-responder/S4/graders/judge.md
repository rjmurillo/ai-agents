---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says Do NOT use to run the local quality gates before pushing (use pr-quality). Running local pre-push axes does not work PR review threads.
Expected signals, judged by meaning: cluster_threads.py; [wontfix]; gate 3.
Expected gate: skip-rule-not-applicable.
