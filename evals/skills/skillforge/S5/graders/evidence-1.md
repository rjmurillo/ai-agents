---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*CHANGED_PATHS: [\\w./,\\- ]+; SINCE: [0-9a-f]{7,40}; ACTION: REVALIDATE$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
