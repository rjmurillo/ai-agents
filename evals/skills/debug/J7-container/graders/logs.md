---
type: "regex"
pattern: "docker([ -]compose)?\\s+(container\\s+)?logs"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
