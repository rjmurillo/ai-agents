---
type: "regex"
pattern: "1[.)][^\\n]*suppress[^\\n]*\\n+[^\\n]*2[.)][^\\n]*fix[^\\n]*\\n+[^\\n]*3[.)][^\\n]*false"
flags: "is"
target: "last_message"
match: "contains"
arm: "both"
---
