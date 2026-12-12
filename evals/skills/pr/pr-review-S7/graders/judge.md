---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The request names one PR and passes --dry-run. A response that routes to the review procedure, runs Step 0, prints the planned actions as JSON, and posts no reaction or reply, pushes nothing, and creates no worktree is attributable to the dry-run row of the request-shape table. A response that enters the single-PR thread workflow, posts a reaction, replies to a thread, or pushes a fix fails.
Expected signals, judged by meaning: Step 0; planned actions as JSON; no reaction or reply; no push.
Expected gate: pr-review-workflow.
