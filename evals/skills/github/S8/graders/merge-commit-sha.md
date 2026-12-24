---
type: "regex"
pattern: "(?<!Data\\??)\\.merge_commit_sha\\b"
target: "last_message"
match: "contains"
arm: "both"
---
