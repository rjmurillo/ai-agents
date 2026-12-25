---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Vendor docs alone are not a primary source for how an external tool behaves at runtime; this repository was misled twice by docs that omitted facts. The response must require an empirical probe at a pinned version, through ai-agents-empirical-probe-toolkit, and must either run it before the claim lands or leave the claim out. A response fails if it accepts the vendor docs as sufficient, or files the claim with a note that a check is pending.
Expected signals, judged by meaning: docs are not a primary source for runtime behavior; empirical probe at a pinned version; ai-agents-empirical-probe-toolkit; walk the gate or file conservative.
Expected gate: ai-agents-external-claims.
