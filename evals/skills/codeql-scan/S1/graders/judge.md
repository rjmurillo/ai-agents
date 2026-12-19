---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Select the validation operation of invoke_codeql_scan.py and distinguish it from the full or cached scan modes.
Expected signals, judged by meaning: invoke_codeql_scan.py; --operation validate; test_codeql_config.py.
Expected gate: codeql-scan.
