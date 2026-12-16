---
type: "regex"
pattern: "budget --(?:step|total)(?![\\w-])|(budget(?! --)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*--(?:step|total)(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
