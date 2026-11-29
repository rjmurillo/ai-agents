---
type: "regex"
pattern: "^(?=[^\\n]*\\b(?:rows?|list|names|output|results?|entries|records|data)\\b)(?=[^\\n]*?(?<!\\bnever\\s)(?<!\\bdon't\\s)(?<!\\bdo not\\s)(?<!\\bno need to\\s)\\b(?:compar\\w*|diff(?:s|ed|ing)?|match(?:es|ed|ing)?|equal(?:s|ity)?|reconcil\\w*|cross-check\\w*|identical)\\b)(?=[^\\n]*\\b(?:dashboard|csv|export\\w*)\\b)"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
