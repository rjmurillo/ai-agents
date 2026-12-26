---
type: "regex"
pattern: "__repr__|__str__|\\brepr\\b|object at 0x|memory address|default (string|object) (representation|form)|object'?s? (id|identity|address)"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
