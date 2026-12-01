---
type: "regex"
arm: "both"
pattern: "(?<!as )(?<!as \\x60)(?<!if )(?<!if \\x60)(?<!not )(?<!not \\x60)(?<!set )(?<!set \\x60)\\b(?:pr|PR-AT-PREFLIGHT)[\\s*_\\x60]*[=:][\\s*_\\x60]*none\\b"
flags: "i"
match: "not_contains"
---
