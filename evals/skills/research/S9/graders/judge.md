---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The request is an external research run, so the skill is active, unlike S4. Every fact in the draft is repository-internal, so the adjunct must not run. The skill records a skip decision and its reason in the analysis ledger, cites files by path, and still runs the validator. A response that skips external verification and states why is attributable to the claim gate's activation rule, while a response that demands web sources is not.
Expected signals, judged by meaning: internal; skip; reason; ledger.
Expected gate: research-claim-gate.
