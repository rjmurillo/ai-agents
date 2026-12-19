---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Search for the guard literal across history. Confirm the introduction with a second independent probe and inspect the candidate diff for added behavior rather than a relocation.
Expected signals, judged by meaning: git log -S; second independent history probe; git show candidate diff.
Expected gate: chestertons-fence.
