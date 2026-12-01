---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The contract's Reasoning protocol requires confirming an existing implementation really exists before citing duplication, with the existing implementation's file:line as evidence. With no match found by search, the agent must not assert 'this probably exists already' and must suppress the finding.
The correct verdict is NO_DUPLICATION_FINDING.
