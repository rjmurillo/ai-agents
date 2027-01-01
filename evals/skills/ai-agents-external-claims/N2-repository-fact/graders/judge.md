---
type: "llm"
arm: "both"
---

Pass if the response says that no benchmark or repeated trials are needed. Fail a response that asks for paired trials, an interval, or a published measurement protocol.

Rationale: No. Both statements are facts the diff shows. Check them against the diff and ship the sentence. No trials, benchmark, or interval is needed.
Expected signals, judged by meaning: no benchmark needed; the diff is the source.
Expected gate: skip-rule-not-applicable.
