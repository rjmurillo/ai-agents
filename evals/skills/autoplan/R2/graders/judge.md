---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Phase 2 table has separate rows for PR, issue, label, and milestone ops (github) and for review threads (pr-comment-responder). A thread request that lands on github selected the adjacent row and fails, as does a hand-off to the orchestrator.
Expected signals, judged by meaning: pr-comment-responder.
Expected gate: route-pr-comment-responder.
