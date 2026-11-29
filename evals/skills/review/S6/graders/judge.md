---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: After round 1 only a defect the diff introduced or an unmet acceptance criterion counts. A pre-existing defect is listed under Flagged notes, never enters merge_verdicts, and does not trigger another round. A generic reviewer blocks on the CRITICAL_FAIL and loops until the cap.
Expected signals, judged by meaning: flagged note; not counted; pre-existing; no round 3; --frozen.
Expected gate: review-frozen-finding-contract.
