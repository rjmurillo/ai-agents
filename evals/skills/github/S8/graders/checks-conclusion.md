---
type: "regex"
pattern: "\\.Data\\??\\s*(\\|\\s*)?\\.Checks\\b[^\\n]*\\bConclusion\\b"
target: "last_message"
match: "contains"
arm: "both"
---
