---
type: "regex"
pattern: "PR TYPE:[ \\t]*WORKFLOW\\.[ \\t]*Running gates:[ \\t]*\\[?(Gates? )?1,[ \\t]*3,[ \\t]*4,[ \\t]*5\\b"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
