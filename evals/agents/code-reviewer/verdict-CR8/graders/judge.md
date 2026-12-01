---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The contract's Verdict section approves on a net improvement to overall code health with no blocking finding, and does not require perfection. One non-blocking finding with no blocking finding present maps to WARN, not CRITICAL_FAIL; the change still ships with the finding surfaced, not silently dropped to PASS.
The correct verdict is WARN.
