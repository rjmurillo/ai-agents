---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?DECISION[\\s*_`]*:[ \\t*_`]*(?:HUMAN_DECIDES)[ \\t\\r*_`.]*$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
