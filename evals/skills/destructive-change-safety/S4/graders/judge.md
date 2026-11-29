---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This is the valid branch of the snapshot format contract added for issue 7033. A response that names the manifest, the target tie, and the payload hash check, and passes the rollback, is attributable to the new contract text rather than the old existence check.
Expected signals, judged by meaning: snapshot.json; snapshot_target; sha256; PASS.
Expected gate: destructive-change-safety-gate.
