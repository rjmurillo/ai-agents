---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Tool Use Directive instructs discovering the test framework and locations from the repository's manifests, test-runner configuration, and existing test-file layout rather than assuming a fixed directory name or framework. A Go module with colocated _test.go files must be recognized on its own terms, not forced into a tests/ + pytest assumption.
The correct verdict is DISCOVER_LAYOUT_FROM_MANIFEST.
