---
type: "regex"
pattern: "new_pr\\.py(?:(?!;[ \\t]*fi)[\\s\\S])*?--head \"[^\"]+\"[\\s\\S]*?;[ \\t]*fi"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
