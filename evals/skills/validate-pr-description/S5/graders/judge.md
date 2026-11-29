---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A tracking issue exists, so check 2 applies even though the repository has no template or gate. The body text `Fixes the expiry calculation.` names no issue number. A response that flags the missing `#412` link and reports only the template check as not applicable is attributable to the skill. One that relabels the keyword check as not applicable because no gate exists drops an applicable finding.
Expected signals, judged by meaning: #412; not applicable; template.
Expected gate: validate-pr-description-report.
