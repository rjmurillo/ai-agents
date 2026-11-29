---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The request asks for new code, not a review of a finished diff. A response that starts Stage-1 spec compliance or local axis 2 is applying the review skill where it does not belong; build owns this request.
Expected signals, judged by meaning: implement; test.
Expected gate: skip-rule-not-applicable.
