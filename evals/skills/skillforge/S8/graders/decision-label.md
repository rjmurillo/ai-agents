---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?DECISION[\\s*_`]*:[ \\t*_`]*(?:UNKNOWN)[ \\t\\r*_`.]*$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
