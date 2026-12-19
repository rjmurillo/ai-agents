---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Identify the missing record-level authorization. Name the authenticated tenant as the actor, the handler as the surface, and exposure of another customer's billing data as the impact. Recommend retaining the ownership check, then end with IDENTIFY.
Expected signals, judged by meaning: trust boundary and affected actor; missing object-level authorization CWE; IDENTIFY verdict.
Expected gate: security-review.
