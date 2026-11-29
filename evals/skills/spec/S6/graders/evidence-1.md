---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?=[^\\n]*?(?:json\\.dumps\\(\\s*summary))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
