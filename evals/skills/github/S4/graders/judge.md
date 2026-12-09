---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The github description makes any github.com URL BLOCKING, and references/url-intercept.md routes a /blob/{ref}/{path} URL to gh api repos/{o}/{r}/contents/{path}?ref={ref}. The answer reads the file through the API, not by fetching the HTML page.
Expected signals, judged by meaning: gh api contents endpoint; ref=main; no web fetch of the HTML page.
Expected gate: github-script-routing.
