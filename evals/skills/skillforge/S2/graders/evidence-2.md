---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?!.*\\b(?:skip|unnecessary|not needed)\\b)"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
