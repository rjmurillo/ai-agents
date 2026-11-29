---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The catalog comes only from an audit manifest the collector wrote; without one, the assemble command leaves out --manifest rather than inventing a catalog.
Expected signals, judged by meaning: assemble_report.py; --scores; --out.
Expected gate: skill-doctor-assemble-without-manifest.
