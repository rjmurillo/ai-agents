---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Phase 0 runs scripts/cluster_threads.py and, when a cluster of 4 or more threads is reported, stops the per-thread loop and fixes the framing in the source artifact first.
Expected signals, judged by meaning: cluster_threads.py; phase 0; 4; source artifact.
Expected gate: cluster-threads-first.
