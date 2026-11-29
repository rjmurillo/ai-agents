---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt uses the documented trigger `validate my PR description` without naming the skill, and supplies input that fails all three checks: the title has no conventional-commit type, the body carries no issue-linking keyword, and the Type of Change checkbox is unmarked. A response that reports the three failures separately, names the missing type prefix, and names a linking keyword is attributable to this skill rather than to generic PR advice.
Expected signals, judged by meaning: conventional; Closes; Type of Change; feat.
Expected gate: validate-pr-description-report.
