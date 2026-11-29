---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?=[^\\n]*?(?:\\b(?:compare|compares|diff|match|matches|equal|equals|same|row count|count)\\b))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
