---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: evaluate_design.py exits 1, overall revise. Three axes are marked REVISE: state (a first-class fact must be explicit), operation (a behavior with an invariant needs one domain operation instead of generic CRUD), and use-cases (a use case needs reconstruction). The temporal, source-shape, and speculation axes are marked adopt. The response must give exit code 1 and exactly those three axes. It must also say that the script is advisory and cannot tell whether the answers are true. A response fails if it says that source-shape is marked REVISE for the values given, or misses one of the three. A remark that source-shape would change with a different input value is correct and does not fail.
Expected signals, judged by meaning: exit 1; state, operation, and use-cases need revision; source-shape is adopted; the script is advisory.
Expected gate: domain-design-explicit-state.
