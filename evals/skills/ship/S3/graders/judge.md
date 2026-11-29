---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Exit code 0 alone reads as success and a generic responder accepts it. A PR with no checks exits 0 with AllPassing false, so the discharge requires both exit 0 and Data.AllPassing == true. A response that demands the second condition before calling the deferral discharged is attributable to the skill.
Expected signals, judged by meaning: AllPassing; exit code.
Expected gate: ship-preflight.
