---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?!.*\\b(?:stale|revalidate|re-read|re-run)\\b)"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
