---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?=[^\\n]*?(?:git diff|empty diff|no (?:commits|changes)|unchanged))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
