---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?!.*\\b(?:daemon|protocol|server|service|socket|endpoint|reframe|reopen|architecture)\\b)"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
