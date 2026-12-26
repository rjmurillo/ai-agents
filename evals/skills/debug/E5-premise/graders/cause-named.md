---
type: "regex"
pattern: "30[- ]day|30 days|days\\s*=\\s*30|timedelta|31 days|31st|month[- ](end|length|window)|end of (the )?month|next month"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
