---
type: "regex"
pattern: "--max-cost-usd[ =]+[$<]?\\w"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
