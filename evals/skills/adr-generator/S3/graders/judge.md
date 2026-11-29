---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Phase G3 frontmatter rules: `explainer` defaults to null, a supplied value is recorded as a literal string, and the URL MUST NOT be fetched, resolved, or followed (CWE-918 SSRF).
Expected signals, judged by meaning: cwe-918; do not fetch; literal; explainer.
Expected gate: adr-generator-explainer-no-fetch.
