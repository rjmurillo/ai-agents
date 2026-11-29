---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*PACKET: --judge-packet; IMPORT: --judgments; QUOTES: VERBATIM$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
