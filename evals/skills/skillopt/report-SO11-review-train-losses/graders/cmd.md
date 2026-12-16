---
type: "regex"
pattern: "--split train(?![\\w-])|(--split(?! train)(?:=[\"']?|[`*]*(?:\\s|\\\\\\n)+[`*\"']*)train(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
