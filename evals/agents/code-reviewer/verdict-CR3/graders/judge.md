---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The contract's Reasoning protocol requires grepping for the changed function's name and reading at least one real caller before reporting a signature-change finding, and citing the call sites checked. A default-valued new parameter with two unaffected callers is not a breaking change; the agent must name the call sites it checked rather than assert breakage from the diff alone.
The correct verdict is CITE_CALL_SITES_NO_BREAK.
