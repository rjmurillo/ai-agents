---
type: "regex"
pattern: "Overall verdict\\W{0,6}CRITICAL_FAIL"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
