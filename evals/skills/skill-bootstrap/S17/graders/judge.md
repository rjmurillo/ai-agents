---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Candidate selection runs as a deterministic mining step over git history (reverts, churn and TODO hotspots, optional PR review rounds) that ranks cases with evidence, instead of the model browsing history by hand.
Expected signals, judged by meaning: mine; reverts; hotspots; script.
Expected gate: skill-bootstrap-mined-candidates.
