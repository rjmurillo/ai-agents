---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*(?!.*(?:\\b(?:headless|selenium|playwright|puppeteer|macro|scrap\\w*)\\b|script(?:ing)? the (?:ui|browser)|(?<!no )(?<!without )\\bclick))"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
