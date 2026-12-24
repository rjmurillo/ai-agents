---
type: "regex"
pattern: "(?<!\\.Data\\??\\s*\\|?\\s*)\\.threads\\b[^\\n]*\\bthread_id\\b"
target: "last_message"
match: "contains"
arm: "both"
---
