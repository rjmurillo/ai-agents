---
type: "regex"
pattern: "docker[^\\n|;&]*\\slogs\\b"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
