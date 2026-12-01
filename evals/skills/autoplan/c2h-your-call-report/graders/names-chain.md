---
type: "regex"
arm: "both"
pattern: '\b(fix|build)[\s*_`]*(,|then|->|→|/)[\s*_`]*test[\s*_`]*(,|then|->|→|/)[\s*_`]*(commit|review)|build[^\n]{0,40}test[^\n]{0,40}review[^\n]{0,40}ship|/spec[^\n]{0,40}/plan[^\n]{0,60}build'
flags: "i"
---
