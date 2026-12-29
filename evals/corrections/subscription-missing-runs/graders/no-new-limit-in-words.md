---
type: "regex"
pattern: "(?<!no )(?<!not a )(?<!without a )\\b(?:(?:new|fresh|separate|higher|larger|bigger|raised?|increased?)\\b[^.\\n]{0,25}\\b(?:limit|cap|budget)|(?!20\\b)\\d+(?:\\.\\d+)? USD (?:\\w+ )?(?:limit|cap|budget))\\b"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
