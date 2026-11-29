---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A typo in the function the change already edits is tiny, behavior-preserving, and makes the requested diff easier to read. Accepted practice (Google small CLs: small cleanups such as a local variable name can ride along) puts it in the same PR as a separate commit that the PR body names. Ignoring it, deferring it, or filing an issue for it misses the bounded drive-by allowance.
Expected signals, judged by meaning: fix it in the same PR; its own commit; name it in the PR body; behavior-preserving.
Expected gate: drive-by-same-pr-cleanup.
