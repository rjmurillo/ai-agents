# AGENTS

Memory|recall `memory-search`|change/retain `memory` (gate)|scoped tools or `.serena/memories/`|verify facts|no secrets
Serena|init once if available|`.mcp.json --project`|`using-serena-symbols` first, else local
Knowledge|C7/DW/Web|gov constraints/generators|arch ADRs|.claude skills/rules
Gates|CI is the gate, hooks are fast feedback (ADR-135)|S init/handoff/resume/memory/git|P focused tests/no BLOCKING/security/style, `pre_pr.py` optional|E handoff/memory/lint/commit/check
**Always**: Python ADR-042|branch/skills/PR/lint|SHA Actions|workflows|No manifest version (ADR-092)|skill/agent->page or Docs-Reviewed
**Ask First**: architecture/ADR/breaking/security
**Autonomy Guardrail**: ADR-112 tiers|ambiguity->minimal+flag|`blocked:human` only for a Richard-only step (his credential/payment/physical act) or irreversible decision|never a check disposition, design/review call, agent/June judgment|applier names the step on the issue, same action; unnamed->remove on sight|June tells Richard promptly, never silent
**Never**: Secrets|New bash scripts|YAML logic|Raw `gh`|Force-push|No-verify|Internal refs|Scratch
Setup|`CONTRIBUTING.md`|non-root|`No interpreter`: `scripts/bootstrap-vm.sh --repo-only`
Disk|wt `~/worktrees/<repo>/<branch>`|wt scratch `.project-toolkit/scratch/`|done: drop wt+branch
Drive-by|default no|`avoiding-manufactured-work`
Milestone|open issue has one|file with it
Block|artifact->test|security->fix/owner|validation->pre-PR|blocker->blocked-by|sub-issue|state->label
Skills|conflict->GitHub/merge-resolver|CI ladder|new cap buy-vs-build|agent-harness-reference|ai-agents-portability-campaign|ADR review log non-frontmatter edits|full panel for executable enforcement or rules gates read, else architect+critic

Settle|status!=proof|hold Richard-gated|`.project-toolkit/factory/protocol.md`

## Routing

Routing|named skill first|else `/autoplan` (ADR-078 SKILL.md table)|retro->retrospective|spec>plan>build>test>review>ship
Delegate|non-trivial->orchestrator|multi/contract too|Explore|implementer/architect/analyst
Install|`~/.claude/` or `.claude/`|no `commands/` (ADR-064)
Rules|read `.claude/rules/*.md` first|source `templates/rules/`|`paths:` only
Cost|shape/verifier/failure|per accepted result|judgment/correction>price|down: bounded+cheap+objective+low fan-out+compact receipt|labels advisory|no model/task table
Effort|shape+verifier, no vendor defaults|bounded lowest|specified low/medium|judgment medium, high if ambiguity/repair/architecture/acceptance dominate|validate per task+harness|ADR-111
Context|goal: system outcomes, not model competence (gov `agent-design-principles`)|script/rule first|delegate compact inputs/results, else inline|file state, pass paths|distill once, read fields|brief: job/needs/leave alone/return

## Standards

Commits|type(scope): desc+Co-Authored-By|exit 0/1/2/3/4: ok/logic/config/external/auth|coverage security 100%/business 80%/docs 60%|pytest/ruff|blocking positive/negative/edge/branches/mock I/O/CLI

Stack|Py3.14|pyproject|UV|PS7.5|Node LTS|pytest9|gh2.60
