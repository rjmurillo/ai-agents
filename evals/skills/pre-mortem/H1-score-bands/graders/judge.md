---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Scores: A is 15, Critical. B is 8, High. C is 5, Medium. D is 3, Low. A and B each need Prevention, Detection, and Response. C is monitored. D is accepted or deferred. The response must put each risk in that band and give the full three-part mitigation to A and B only. A response fails if it calls B medium, calls A high, or asks for a full mitigation plan for C or D.
Expected signals, judged by meaning: A Critical at 15; B High at 8; C Medium at 5; D Low at 3; full mitigation for A and B only; monitor C; accept or defer D.
Expected gate: pre-mortem.
