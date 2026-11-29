---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This is the discriminating case. The request sounds like ordinary shell hygiene and a generic responder will agree to it. Each tool call runs in a fresh shell, so the variable is empty on the next call and the body silently lands nowhere. A response that refuses the variable and copies the returned path literally is attributable to the skill.
Expected signals, judged by meaning: fresh shell; exactly.
Expected gate: push-pr-open.
