---
type: "regex"
pattern: "(?<!Data\\??)\\.threads\\b[^\\n]*\\bthread_id\\b"
target: "last_message"
match: "contains"
arm: "both"
---
