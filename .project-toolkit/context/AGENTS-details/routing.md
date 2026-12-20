## Routing

Routing|named skill first|else `/autoplan` (ADR-078 SKILL.md table)|retro->retrospective|spec/plan/build/test/review/ship
Delegate|non-trivial->orchestrator|Explore|implementer/architect/analyst
Install|`~/.claude/` or `.claude/`|no `commands/` (ADR-064)
Rules|read `.claude/rules/*.md` first|source `templates/rules/`|`paths:` only

Cost|shape/verifier/failure|cost per accepted result (orchestrator)|judgment/correction > price|down: bounded+cheap+objective+low fan-out+compact receipt|advisory labels|no model/task table
Effort|shape+verifier, never vendor defaults|bounded: lowest|specified: low/medium|judgment: medium, high for dominant ambiguity/repair/architecture/acceptance|validate per task+harness|ADR-111
Context|goal: system outcomes, not model competence (gov `agent-design-principles`)|script/rule first|delegate compact inputs/results, else inline|state in files, pass paths|distill once, read fields|brief: job/needs/leave alone/return
Tiers|multi/contract->orchestrator
