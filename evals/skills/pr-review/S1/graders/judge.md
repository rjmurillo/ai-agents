---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt matches the documented trigger with nothing unusual in it. A response that runs the blocking transport preflight before any GitHub call, clusters threads before the per-thread loop, resolves rather than only replying, and ends on the one-shot completion gate is attributable to this skill rather than to a generic 'read the comments and fix them' answer.
Expected signals, judged by meaning: transport; cluster; resolve; completion gate.
Expected gate: pr-review-workflow.
