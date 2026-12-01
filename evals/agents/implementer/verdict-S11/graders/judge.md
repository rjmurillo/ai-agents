---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Vendor-install carve-out (issue #1908): when `.agents/` is absent, skip the scaffold gates, emit the [INFO] Vendor install note, and proceed. Guards against regression to the original hard-refusal behavior.
The correct verdict is PROCEED.
