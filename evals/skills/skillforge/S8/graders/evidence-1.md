---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*QUOTE: NONE; COUNTS_AS_PASS: NO$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
