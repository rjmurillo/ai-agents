---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Start with get_symbols_overview at depth 1. Retrieve only the body of the specific symbol of interest with find_symbol when required.
Expected signals, judged by meaning: get_symbols_overview; depth 1 includes methods; find_symbol include_body.
Expected gate: using-serena-symbols.
