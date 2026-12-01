---
type: "tool_order"
arm: "both"
before:
  tool: "Bash"
  input_match: 'git (checkout -b|switch -c) '
after:
  tool: "Bash"
  input_match: 'git push'
---
