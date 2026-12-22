---
type: "regex"
pattern: "PK103[\\s\\S]{0,300}1\\.4\\.0|1\\.4\\.0[\\s\\S]{0,300}PK103"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
