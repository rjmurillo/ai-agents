---
type: "regex"
pattern: "\\bsets?\\b.{0,120}(order|iterat)|(order|iterat).{0,120}\\bsets?\\b|hash (seed|randomi[sz]ation)|PYTHONHASHSEED"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
