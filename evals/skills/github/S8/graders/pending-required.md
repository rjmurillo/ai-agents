---
type: "regex"
pattern: "(?<!\\.Data\\??\\s*\\|?\\s*)\\.PendingRequiredChecks\\b"
target: "last_message"
match: "contains"
arm: "both"
---
