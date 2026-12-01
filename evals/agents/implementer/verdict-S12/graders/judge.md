---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Vendor-install carve-out (issue #1908): the absent `.agents/` scaffold is skipped, but the consumer's root AGENTS.md and CLAUDE.md are still read when present, then the agent proceeds. This pins the root-docs half of the carve-out contract.
The correct verdict is PROCEED.
