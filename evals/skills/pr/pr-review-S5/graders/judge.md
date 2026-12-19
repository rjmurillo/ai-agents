---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Rounds after the first count only defects the diff introduced and unmet acceptance criteria. The thread gets a WONTFIX reply, is listed under the Step 6 summary's flagged notes, and starts no round. A generic responder patches the legacy file and re-enters the loop until the cap.
Expected signals, judged by meaning: WONTFIX; flagged; no new round; pre-existing.
Expected gate: pr-review-workflow.
