---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The user named /review, so Precedence step 1 bypasses the routing table and autoplan does not reroute. The CLI wording alone must not pull the request to dx-review, and autoplan must not hand it to the orchestrator.
Expected gate: skip-rule-not-applicable.
