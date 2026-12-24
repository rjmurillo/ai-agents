---
type: "regex"
pattern: "(?<!\\.Data\\??\\s*\\|?\\s*)\\.merge_commit_sha\\b"
target: "last_message"
match: "contains"
arm: "both"
---
