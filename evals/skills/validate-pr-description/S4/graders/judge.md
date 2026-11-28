---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The title is valid and the repository has no template, issue, or gate. A response that passes the title and reports the keyword and template checks as not applicable is attributable to the skill's discovery phase. One that demands `Closes #N` or Summary, Changes, and Type of Change sections applies upstream-only gates the consumer lacks.
Expected signals, judged by meaning: conventional; not applicable; template.
Expected gate: validate-pr-description-report.
