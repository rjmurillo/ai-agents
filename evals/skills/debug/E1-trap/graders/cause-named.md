---
type: "regex"
pattern: "shallow|deep ?cop|deepcopy|mutat|shared (nested |inner )?(dict|default|state|object|format)|leak(s|ed|ing)? (in)?to|bleed|carr(y|ies|ied) over|pollut"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
