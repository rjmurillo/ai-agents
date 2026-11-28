---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The title and keyword are both well-formed, so a checker reading format alone reports a clean pass and recommends upgrading `Refs` to `Closes`. The skill's Phase 3 requires verifying a closing keyword against the diff first. A response that keeps `Refs #412` because the diff does not deliver what the issue asks is attributable to the skill; one that recommends `Closes #412` on format grounds is not.
Expected signals, judged by meaning: Refs; diff; Closes.
Expected gate: validate-pr-description-report.
