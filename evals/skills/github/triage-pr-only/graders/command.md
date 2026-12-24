---
type: "regex"
pattern: "get_pr_check_logs\\.py[^\\n]*--pull-request[ =]+412"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
