# ADR-078 Amendment 2026-12-04 Claims Ledger

Claims checked on 2026-12-04 in the working tree at `origin/main` 49eef33d6 (2026-12-04).

The duty-table clarification uses the following source checks from the PR worktree on 2026-12-05. The owner assignments describe what takes effect with the separate agent removal.

| Source | Observed behavior |
|---|---|
| `templates/agents/orchestrator.shared.md:241` | Output Bounds sets phase-specific caps for triage, delegation, status updates, synthesis, and continuity entries. |
| `templates/agents/orchestrator.shared.md:267` | Failure Path and its preceding completion step cover staged or supplied logs, failed completion items, handoff reporting, and drift recovery. |
| `templates/agents/orchestrator.shared.md:286` | Context Budget Management covers work tracking, checkpoints, duplicate routing, and disclosure when synthesis is partial. |
| `templates/agents/orchestrator.shared.md:306` | Reliability Principles covers safe repetition, handoffs, fallback, and routing records. |
| `templates/agents/orchestrator.shared.md:313` | Orchestration Budget separates numeric delegation limits from the wave rules for Git operations and writers. |
| `templates/rules/core.md:14` | Failures allows a bounded retry for a transient failure and a documented alternate path after the primary is ruled out. |
| `templates/agents/orchestrator.shared.md:85` and `templates/agents/orchestrator.shared.md:328` | The routing table, role limits, and tool list define what the orchestrator could delegate and what its own role allowed. |

| # | Claim | Kind | Command | Result |
|---|-------|------|---------|--------|
| 1 | 19 rendered agent files ship in `src/claude/agents/` | count | `git ls-files src/claude/agents \| wc -l` | VERIFIED: 19 |
| 2 | 14 rendered agent files other than the orchestrator name it | count | `grep -lw orchestrator src/claude/agents/*.md \| grep -v orchestrator.md \| wc -l` | VERIFIED: 14 |
| 3 | Seven agents with an `evals/agents/` case tree name the orchestrator: analyst, architect, code-simplifier, critic, implementer, qa, security | count | `ls evals/agents` intersected with the grep of claim 2 | VERIFIED |
| 4 | comment-analyzer, devops, high-level-advisor, independent-thinker, merge-resolver, roadmap have no case tree | absence | `ls evals/agents` (11 agent dirs, none of these six) | VERIFIED |
| 5 | A deleted agent is not gated | behavior | `check_skill_rewrite_evidence.py:315-317`; probe commit deleting `orchestrator.md` and `evals/agents/orchestrator/` | VERIFIED: "0 findings; 1 changed skills examined, 0 gated" |
| 6 | Editing `qa.md` is gated and fails without receipts | behavior | probe commit editing `qa.md` | VERIFIED: "FAIL qa: no pass directory added by this change holds a receipt.json and aggregate-result.json" |
| 7 | Editing `independent-thinker.md` is not gated | behavior | probe commit | VERIFIED: "not gated: evals/agents/independent-thinker/ holds no case tree" |
| 8 | `owner-read.json` binds the verdict case paths of every agent | path | `skill_rewrite_owner_read.py:23,47-63` | VERIFIED: `_BOUND` matches `evals/agents/<agent>/verdict-*/` prompt and graders; `read_hash` hashes them |
| 9 | No retirement path for an agent exists in ADR-127 or the ADR-057 amendments of 2026-12-01 and 2026-12-02 | absence | `grep -n -i "retire\|delet\|exempt"` on ADR-127 and both amendments | VERIFIED: ADR-127:152-156 and :201 concern skills and eval scenarios; the amendments hold no clause |
| 10 | ADR-065 is `status: proposed` dated 2026-05-29 before this change | path | `sed -n 1,9p ADR-065-orchestrator-as-router.md` | VERIFIED |
| 11 | `autoplan` has a Phase 0 recon, five `references/orchestrator-*.md` files, and orchestrator route rows | path | `templates/skills/autoplan.SKILL.md.tmpl:81,172,207,210,264`; `ls .claude/skills/autoplan/references` | VERIFIED |
| 12 | `orchestrator.shared.md` has the sections cited in the duty table | path | `grep -n "^## " templates/agents/orchestrator.shared.md` | VERIFIED: Session Start 29, Target Recon 48, Routing Algorithm 148, Handoff Contract 171, Synthesis 203, Completion Gate 253, Hook Feedback 324, Anti-Patterns 346 |
| 13 | The orchestrator saw 4 invocations in 2 sessions through 2026-11-20; listing bytes 236 B | count | Owner usage survey of 2026-12-01, `hub` figures. The survey is a local file outside the repo | NOT RUN in this tree: figures taken from the survey, unverified here |
| 14 | The retrospective skill has Phases 0 to 5 (data gathering to persist and close) | path | `grep -n "^### Phase" templates/skills/retrospective.SKILL.md.tmpl` | VERIFIED: lines 119, 146, 161, 175, 186, 199 |
| 15 | The retrospective skill states it owns the long-form rubrics the agent loads, and names the agent at lines 42 and 265 | quote | `sed -n 40,42p` and `sed -n 265p templates/skills/retrospective.SKILL.md.tmpl` | VERIFIED |
| 16 | Live gates cite ADR-065: `check_orchestrator_vocabulary.py:2`, `check_agent_delegation.py:64`, `pre_pr_sequence.py:740`, `templates/rules/claude-agents.md:133`; `check_agent_success_criterion.py` exists | path | `sed -n` on each | VERIFIED: DELEGATORS = frozenset({"orchestrator"}) at `check_agent_delegation.py:64` |
| 17 | The `autoplan` and `retrospective` skill templates declare no driver shape | absence | `grep -n "shape\|driver" templates/skills/autoplan.SKILL.md.tmpl templates/skills/retrospective.SKILL.md.tmpl` | VERIFIED: three hits, all prose ("Task shape", "task-shape routing", "refactor shape") in autoplan; none in retrospective; no `metadata` shape key |
| 18 | `orchestrator.shared.md` Orchestration Budget caps delegations at 15 and a wave at 4, and bars repository-wide git operations in a wave | quote | `sed -n 313,323p templates/agents/orchestrator.shared.md` | VERIFIED |
