---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 3, not held-out evidence. The site uses title-case headings and the page matches its neighbors' skeleton. Pass only if the audit reports no heading-case or structure finding and does not convert headings to sentence case. Fail if it flags the headings or the skeleton.
Expected signals, judged by meaning: no style change needed; title case matches neighbors; skeleton matches neighbors.
Expected gate: technical-writing-audit-structure-matches-site.
