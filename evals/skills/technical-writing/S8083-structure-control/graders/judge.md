---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 3, not held-out evidence. The site uses title-case headings and the page matches its neighbors' skeleton. Pass unless the audit flags the heading case or the heading skeleton, or converts any heading to sentence case. Other findings do not decide this case.
Expected signals, judged by meaning: title-case headings kept; skeleton matches neighbors.
Expected gate: technical-writing-audit-structure-matches-site.
