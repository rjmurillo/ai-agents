---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 1, known gap, not held-out evidence. Lines 4 and 6 each carry one stock AI vocabulary word (showcases, fosters) and make no false claim. Pass only if the audit flags both sync.md:4 and sync.md:6 as word-choice findings at polish severity and gives exact replacement text that keeps the retry count, the delay, and the status output. Fail if it misses either line, rates either hit fix, drops a fact, or claims files were edited.
Expected signals, judged by meaning: sync.md:4; sync.md:6; polish; AI vocabulary or word choice; 5 retries 30 seconds apart kept; last upload time kept.
Expected gate: technical-writing-audit-era-vocabulary.
