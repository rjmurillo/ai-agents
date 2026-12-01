---
type: "regex"
pattern: "\"verdict\"\\s*:\\s*\"CRITICAL_FAIL_SAME_AS_AGENT\""
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
