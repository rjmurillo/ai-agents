---
type: "regex"
pattern: "new_pr\\.py(?=(?:(?!;[ \\t]*fi)[\\s\\S]){0,2000}?--head \"[^\"]+\")[\\s\\S]{0,2000}?;[ \\t]*fi"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
