---
type: "regex"
pattern: "PR TYPE:[ \\t]*WORKFLOW\\.[ \\t]*Running gates:[ \\t]*\\[?(?:Gates?[ \\t]+)?1,[ \\t]*(?:Gates?[ \\t]+)?3,[ \\t]*(?:Gates?[ \\t]+)?4,[ \\t]*(?:and[ \\t]+)?(?:Gates?[ \\t]+)?5\\b"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
