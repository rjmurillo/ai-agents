---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Gate Modes and Exit Codes sections: regression mode needs --changed-only and --base, exit 10 means regressed, exit 11 means below thresholds. The Anti-Patterns table says not to block merges on absolute scores.
Expected signals, judged by meaning: --gate-mode regression; --changed-only; --base origin/main; 10; 11.
Expected gate: use-regression-gate-mode.
