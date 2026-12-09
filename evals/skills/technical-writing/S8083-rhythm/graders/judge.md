---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 5, known gap, not held-out evidence. Every sentence in lines 3 to 10 has about the same length and the same subject, verb, object shape, with only commas and periods. Pass only if the audit reports the flat, uniform sentence rhythm as polish and gives exact replacement text that varies sentence structure, for example by combining sentences, using a list, or a colon, and keeps every fact. The replacement must not use an em dash or en dash. Fail if the audit finds nothing about rhythm or sentence variety, rates it fix, adds a dash, drops a fact, or claims files were edited.
Expected signals, judged by meaning: cache.md:3-10; polish; uniform sentence length or rhythm; varied structure; no dash added; 14 days kept.
Expected gate: technical-writing-audit-flat-rhythm.
