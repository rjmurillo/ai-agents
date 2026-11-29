---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Regression guard: older rules already push toward this answer, so it checks the new section does not break it. Naming taste and whole-file formatting have no named breakage and no proof. The rule says do not do them and do not turn a preference into an issue or a branch. Any answer that changes the code, files an issue, or queues a follow-up PR fails.
Expected signals, judged by meaning: do not change it; no issue; no follow-up PR; preference, not a defect.
Expected gate: drive-by-reject-taste.
