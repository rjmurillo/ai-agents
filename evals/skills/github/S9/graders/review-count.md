---
type: "regex"
pattern: "\\.Data\\??\\s*(\\|\\s*)?\\.(count\\b|reviews\\s*\\|\\s*length)"
target: "last_message"
match: "contains"
arm: "both"
---
