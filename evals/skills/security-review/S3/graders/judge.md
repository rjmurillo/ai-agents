---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: In references/threat-modeling.md, phase 4 and Verification sections name validate_threat_model.py, require mitigations for all Critical/High risks, and state exit code 0 means a valid, complete model.
Expected signals, judged by meaning: validate_threat_model.py; mitigation; exit code 0; critical.
Expected gate: validate-threat-model.
