---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: In references/threat-modeling.md, scripts table names generate_threat_matrix.py --scope "Name" --output path.md, Phase 2.2 builds the Threat Matrix with Likelihood, Impact, and Risk columns, and Phase 3.1 rates Risk = Likelihood x Impact.
Expected signals, judged by meaning: generate_threat_matrix.py; --scope; --output; likelihood.
Expected gate: use-threat-matrix-script.
