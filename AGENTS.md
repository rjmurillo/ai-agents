# AGENTS

Memory|recall `memory-search`|change `memory` (gate)|retain `memory`|scoped tools or `.serena/memories/`|verify facts|no secrets
Serena|init once if available|`.mcp.json --project` startup|`using-serena-symbols` first, else local search
Knowledge|C7/DW/Web/mem|gov constraints/generators|arch ADRs|.claude skills/rules
Gates|S init/handoff/resume/memory/git|P `pre_pr.py`/no BLOCKING/security/style|E handoff/memory/lint/commit/check
**Always**: Python ADR-042|branch/skills/PR/lint|SHA Actions|workflows|No manifest version (ADR-092)|skill/agent->page or Docs-Reviewed
**Ask First**: architecture/ADR/breaking/security
**Autonomy Guardrail**: ADR-112 tiers|irreversible->human|ambiguity->minimal+flag
**Never**: Secrets|New bash scripts|YAML logic|Raw `gh`|Force-push|No-verify|Internal refs|Scratch
Setup|one command, `CONTRIBUTING.md` Setup Steps|non-root
Disk|wt `~/worktrees/<repo>/<branch>`|wt scratch `.project-toolkit/scratch/`|done: remove wt+branch
Drive-by|default no|`avoiding-manufactured-work`
Block|artifact->test|security->fix/owner|validation->pre-PR|blocker->blocked-by|sub-issue|state->label
Skills|conflict->GitHub/merge-resolver|CI ladder|new cap buy-vs-build|agent-harness-reference|ai-agents-portability-campaign|ADR review log non-frontmatter edits|full panel for executable enforcement or rules gates read, else architect+critic

## Maintainer review before settling

Completed status proves nothing. Read the full thread, state its brief, and
list all outstanding items as done/dead with cited evidence or live. Before
settling, create or verify and record each live successor. Hold Richard-gated
threads open and name the item to June. See `.project-toolkit/factory/protocol.md`.

## Routing

Routing|named skill first|else `/autoplan` (ADR-078 SKILL.md table)|retro->retrospective|spec/plan/build/test/review/ship
Delegate|non-trivial or multi->orchestrator|Explore|implementer/architect/analyst
Install|`~/.claude/` or `.claude/`|no `commands/` (ADR-064)
Rules|read `.claude/rules/*.md` first|source `templates/rules/`|`paths:` only

Cost|shape/verifier/failure|cost per accepted result (orchestrator)|judgment/correction > price|down: bounded+cheap+objective+low fan-out+compact receipt|advisory labels|no model/task table
Effort|shape+verifier, never vendor defaults|bounded: lowest|specified: low/medium|judgment: medium, high for dominant ambiguity/repair/architecture/acceptance|validate per task+harness|ADR-111
Context|system outcomes (`agent-design-principles`)|script/rule first|delegate compact inputs/results, else inline|state in files, pass paths|distill once, read fields|brief: job/needs/leave alone/return
Tiers|delegation contract->orchestrator

## Standards

Commits|type(scope): desc + Co-Authored-By|exit 0/1/2/3/4: ok/logic/config/external/auth|coverage security 100%, business 80%, docs 60%|pytest/ruff|blocking positive/negative/edge/branches/mock I/O/CLI

Stack|Py3.14|pyproject|UV|PS7.5|Node LTS|pytest9|gh2.60
