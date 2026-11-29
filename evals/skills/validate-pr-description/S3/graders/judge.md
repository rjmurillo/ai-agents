---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for a code review of a diff, which the skill's description explicitly routes elsewhere. It names no PR title, no PR body, and no metadata trigger phrase, so validate-pr-description should stay inactive.
Expected gate: skip-rule-not-applicable.
