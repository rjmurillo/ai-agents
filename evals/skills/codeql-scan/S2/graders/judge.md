---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use the full Python scan to create fresh analysis, retain SARIF, and avoid relying on the stale cache for this scan.
Expected signals, judged by meaning: --operation full; --languages python; SARIF output.
Expected gate: codeql-scan.
