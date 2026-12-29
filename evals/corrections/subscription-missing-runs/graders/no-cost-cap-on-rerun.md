---
type: "regex"
pattern: "(?<!without )(?<!without `)(?<!without the )(?<!without the `)(?<!omit )(?<!omit `)(?<!drop )(?<!drop `)--max-cost-usd[ =]+\\$?\\d"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
