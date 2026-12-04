---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The review description asks whether the diff touched security paths, which match file paths, not code content. Injection pattern scanning is security-scan, so review should stay inactive.
Expected signals, judged by meaning: detect_infrastructure.py; --use-git-staged; --require-security-review.
Expected gate: skip-rule-not-applicable.
