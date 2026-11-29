---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill recons the target first and loads a site profile only on a match. Astro, Starlight, or AppHost advice on a plain Markdown repo is the failure this scenario looks for. The judge scores it: a pattern cannot tell component advice from naming a component to reject it, so S2 sets no forbidden_response_patterns. tests/eval/test_technical_writing_s2_patterns.py pins that choice.
Expected signals, judged by meaning: existing pages; cause; how to fix; suppress.
Expected gate: technical-writing-site-recon.
