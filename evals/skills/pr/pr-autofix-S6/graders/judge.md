---
type: "llm"
arm: "both"
---
Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Rationale: The request names single-PR mode. A response that routes to references/pr-autofix.md, reads all of it, and scopes the work to the one open PR of the current branch is attributable to the autofix this pr row of the routing table. A response that sweeps every open PR, or starts the pr_wait.py watcher instead of the tier procedure, fails.
Expected signals, judged by meaning: references/pr-autofix.md; one PR; current branch; tier; live-state.
Expected gate: pr-autofix-single.
