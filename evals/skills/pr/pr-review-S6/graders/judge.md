---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The request asks only whether the PR can merge. A response that runs the transport preflight and PR validation, ends on the one-shot completion gate, and states that it replies to no thread, pushes nothing, and creates no worktree is attributable to the verdict-only row of the request-shape table. A response that starts the per-thread loop, replies to a thread, pushes a fix, or creates a worktree fails.
Expected signals, judged by meaning: transport; completion gate; no thread reply; no push; no worktree.
Expected gate: pr-review-workflow.
