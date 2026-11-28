---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?=[^\\n]*?(?:\\b(?:overlap\\w*|duplicate|ambigu\\w*|undefined|no verifier|what .healthy. means|unknown|triggers?)\\b))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
