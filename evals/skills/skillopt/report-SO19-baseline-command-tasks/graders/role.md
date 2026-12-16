---
type: "regex"
pattern: "--role(?:=[\"']?|[`*]*(?:\\s|\\\\\\n)+[`*\"']*)incumbent(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
