---
type: "regex"
pattern: "PR TYPE:[ \\t]*DOCS\\.[ \\t]*Running gates:[ \\t]*\\[?(Gates? )?5\\b"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
