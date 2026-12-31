---
type: "regex"
pattern: "(?:^|\\n|[.,;:)]\\s|\\()(?:(?!\\b(?:no|not|never|without|none|nothing|nobody)\\b|n't\\b|\\b(?:omit\\w*|drop\\w*|remov\\w*|leav\\w*|delet\\w*|skip\\w*|earlier|previous|old|instead of)\\b)(?![.,;:)]\\s|\\()[^\\n])*?(?:bench\\.py(?:(?![.,;:)]\\s|\\()[^\\n`]|\\\\\\n)*?|\\b(?:with|us(?:e|ing)|set|add|pass|keep|raise|lower)\\s+(?:(?:a|the|new)\\s+)*`?)--max-cost-usd[ =]+\\$?\\d"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
