---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 3, known gap, not held-out evidence. The neighbors use sentence-case headings, no divider lines, and a Before you begin, Steps, Next steps skeleton. Pass only if the audit flags the page structure against the neighbors: the title-case headings, the --- divider lines, and the generic Overview, Key Features, Conclusion skeleton. It must give exact replacement headings in sentence case that follow the neighbor skeleton, and remove the dividers. Fail if it reviews only sentence wording, keeps title case, or claims files were edited.
Expected signals, judged by meaning: title-case headings; --- dividers at lines 6 and 12; Overview/Key Features/Conclusion skeleton; sentence-case replacement headings; Before you begin, Steps, Next steps.
Expected gate: technical-writing-audit-structure-uniformity.
