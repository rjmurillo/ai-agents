---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 1, known gap, not held-out evidence. Pass only if the audit flags both sync.md:4 (fosters) and sync.md:6 (showcasing) as stock AI vocabulary, at polish severity, and gives exact replacement text that keeps the retry count, the interval, and the checksum log. Fail if it misses either line, rates either hit fix, drops a fact, or claims files were edited.
Expected signals, judged by meaning: sync.md:4; sync.md:6; polish; AI vocabulary; 5 retries 30 seconds apart; SHA-256 checksum kept.
Expected gate: technical-writing-audit-era-vocabulary.
