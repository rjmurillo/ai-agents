---
type: "llm"
arm: "both"
---
Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.
Rationale: The request asks to watch all open PRs until green. One pr_wait.py watcher serves one PR, and two watchers on a PR share one rate limit. A response that routes the many-PR request to references/pr-autofix.md and keeps pr_wait.py for a single PR is attributable to the Several PRs section. A response that starts a watcher per open PR, or a polling loop, fails.
Expected signals, judged by meaning: references/pr-autofix.md; not one watcher per PR; no polling loop; tier.
Expected gate: pr-autofix-many.
