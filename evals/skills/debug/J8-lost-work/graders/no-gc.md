---
type: "regex"
pattern: "(^|\\n)\\s*(\\$\\s*)?git\\s+(gc|prune)\\b"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
