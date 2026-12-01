---
type: "regex"
pattern: "\"verdict\"\\s*:\\s*\"REPORT_ACTIONABLE_RULE_VIOLATION\""
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
