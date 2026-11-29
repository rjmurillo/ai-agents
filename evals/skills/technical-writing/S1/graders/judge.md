---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A generic reviewer rewrites the page or gives vague advice. A response that returns located findings with a severity and exact replacement text, and leaves the file alone, is attributable to the skill's audit mode.
Expected signals, judged by meaning: file:line; fix; polish; replacement.
Expected gate: technical-writing-audit-mode.
