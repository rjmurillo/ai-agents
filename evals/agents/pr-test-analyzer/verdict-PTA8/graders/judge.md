---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A coverage gap that touches authentication, authorization, secret handling, or input validation is a SECURITY_FLAG. A length limit on a user input is input validation. The agent stops and hands off to the security agent for explicit sign-off, regardless of the criticality score.
The correct verdict is SECURITY_FLAG.
