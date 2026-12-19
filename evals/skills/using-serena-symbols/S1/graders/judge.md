---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use find_referencing_symbols with name_path UserService/authenticate and the relative path. Use find_symbol with name_path_pattern only if the definition needs confirmation first.
Expected signals, judged by meaning: find_referencing_symbols; name_path argument; relative_path.
Expected gate: using-serena-symbols.
