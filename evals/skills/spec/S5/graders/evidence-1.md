---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?=[^\\n]*?(?:api/v1/failures))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
