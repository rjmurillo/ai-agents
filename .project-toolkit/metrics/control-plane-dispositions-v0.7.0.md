---
# taste-lint: ignore file-size, per-candidate disposition ledger with a REQ-022 evidence obligation per row; splitting renumbers rows other artifacts cite by name and breaks the cohort's audit trail.
type: metrics
id: control-plane-dispositions-v0.7.0
title: Control-plane disposition ledger for v0.7.0
epic: EPIC-5456
baseline_sha: 53ffe92c264884904865bf437cbb3ab043e79a27
baseline_path: .project-toolkit/metrics/control-plane-baseline-v0.7.0.json
created: 2026-09-11
status: draft
---

# Control-plane disposition ledger, v0.7.0

Satisfies REQ-022. One row per epic-named candidate, plus the redundancy
this cohort's own research surfaced. Pinned baseline: commit
`53ffe92c264884904865bf437cbb3ab043e79a27`
(`.project-toolkit/metrics/control-plane-baseline-v0.7.0.json`, not yet merged to
`main` at the time this ledger was written; cited by path per the
disposition contract). Depends on PR #5725 for the baseline file paths;
merge after it.

## Rows

### #5394, Serena thinning

- Class: `EXPERIMENT`
- Owner: issue #5394
- Consumers: `.serena/memories/**`, whichever agent reads Serena at session
  start
- Evidence: `gh issue view 5394` state `OPEN`; blocked-by #5391 (`OPEN`),
  #5392 (`OPEN`), #5393 (`OPEN`). Priority label `P3`.
- Rationale: #5394 cannot start; its own body states "Blocked by #5391,
  #5392, #5393" and "Do not perform final cleanup until the placement
  contract and both extraction streams are merged." All three blockers are
  open. Value is real (baseline counts 1,037 Serena memories,
  `policy_owners.serena_memories`) but unmeasured until the blockers land,
  so `EXPERIMENT` rather than `KEEP` or `DELETE`: the mechanism has a
  defined bounded scope (#5394's cleanup algorithm) once its inputs exist.

### #5395, code-reviewer consolidation

- Class: `EXPERIMENT`
- Owner: issue #5395
- Consumers: `.claude/agents/code-reviewer.md`, `/review` (Stage-2 axes),
  reviewers who invoke the agent directly
- Evidence: `.claude/agents/code-reviewer.md:1-15`. Line 3: "Use this
  agent when you need to review code changes for correctness, discovered
  project-convention compliance, and duplicated logic." Line 4: `model:
  haiku`. Line 15: "You are a read-only code reviewer." Separately,
  `.claude/skills/review/SKILL.md:27-29`: canonical axis set is 11
  Stage-2 axes plus `spec-compliance`, auto-discovered from
  `references/*.md`. Overlap found on direct comparison.
  `.claude/skills/review/references/code-quality.md:10` reviews
  "maintainability of the code it changes: how cohesive, loosely coupled,
  encapsulated, testable, and non-redundant"; `code-reviewer.md:3` reviews
  "duplicated logic". Both surfaces check for the same redundancy defect
  under different names. `.claude/skills/review/references/analyst.md:66`
  ("Do not emit a finding that duplicates another axis") shows the
  canonical pipeline already anticipates cross-axis overlap between its
  own 11 axes, but names no rule covering the agent, which sits outside
  that set. `gh issue view 5395` state `OPEN`, blocked by #5396 (`OPEN`).
- Rationale: the two surfaces are not identical (agent: ad hoc invocation,
  read-only, Haiku-cost, correctness plus duplication; skill: the
  canonical 11-axis pipeline with `analyst`/`architect`/`security`/etc.
  roles), so this is not a clean duplicate-owner `MERGE` today. But the
  redundancy-detection overlap between `code-reviewer` and the
  `code-quality` axis is real, not merely a naming coincidence, which is
  exactly what a bounded ablation should resolve: run one review cycle
  with `code-reviewer` disabled and confirm `code-quality` still catches
  the duplication findings the agent used to report. #5395's own body
  frames the broader question as "whether `code-reviewer` should remain
  an agent at all," a design question this overlap sharpens but does not
  settle. Blocked by #5396, itself blocked. `EXPERIMENT`: the overlap is
  measured, the ablation is unrun, so this is neither `KEEP` (no
  completed justification exists) nor `DELETE` (no evidence the agent's
  distinct correctness/convention findings are covered elsewhere); `MERGE`
  is blocked on #5396's capability-ownership mechanism landing first.

### #5396, capability DAG

- Class: `EXPERIMENT`
- Owner: issue #5396
- Consumers: #5395, #5404 (via its dependency list), any future capability
  ownership tracking
- Evidence: `gh issue view 5396` state `OPEN`. Epic #5456 Execution section:
  "reduce policy owners rather than adding a second graph authority."
- Rationale: the epic's own text is a caution against this mechanism, not
  an endorsement. #5396 proposes a new dependency-graph/ownership registry;
  the epic's Abort-if clause 3 forbids "a new registry, evaluator, ratchet,
  or governance layer before deleting the mechanism it was meant to
  simplify." No evidence in this cohort's research shows #5396 has started
  or has a scoped, bounded ablation. `EXPERIMENT` records that the value is
  uncertain and the epic itself flags the risk of over-scoping it into a
  second graph authority; it does not clear to `KEEP` (nothing built and
  measured yet) and should not be `DELETE`'d outright since capability
  ownership confusion is a named epic problem.

### #5404, terminal-state contract

- Class: `KEEP`
- Owner: `.claude/rules/core.md` (Task Completion Contract and
  Completion-Tail Audit sections), ADR-105 and ADR-129
- Consumers: every agent template composing task-completion semantics
  (orchestrator, critic, qa, implementer); every skill lifecycle command
- Evidence: PR #5506 (`fix(rules): add terminal-state invariant to stop
  completed agent runs`, merge commit `a7c3626880decc7f3c7c7e65fc6278a481e88637`,
  state `MERGED`); PR #5537 (`docs(architecture): ADR-105 terminal-state
  completion contract, superseding PR #5433`, merge commit
  `fa0b0258eea37deb19d5cf5c50a386a01031fca1`, state `MERGED`); `gh issue
  view 5404` state `OPEN` (the issue tracks the design, the contract it
  requested has already shipped). Live guard, not provenance alone:
  `tests/test_completion_terminal_contracts.py:132-135`, function
  `test_core_carries_the_terminal_contract`, asserts
  `TERMINAL_CONTRACT_PHRASES` are present in every `core.md`
  path; `tests/evals/completion-terminal-runtime-fixtures.json` exists on
  this branch, its `_scope_note` field naming issue #5404 directly as a
  regression backstop for the completion-tail audit. Both files were
  opened and confirmed present this session.
- **Current outcome protected**: an agent that satisfies a request and
  then keeps working on scope nobody asked for, or appends an unsolicited
  continuation prompt ("Want me to also...") after a terminal response,
  per #5404's Problem section.
- **Evidence failure occurs**: #5404's body cites the concrete failure
  pattern (execution continuation, response reopening) and its own
  scenario matrix (14 scenarios); the mechanism ships as always-on rule
  content, counted in the baseline's `always_loaded` figures.
- **Why simpler insufficient**: a per-agent instruction would duplicate
  policy across every template; #5404's design explicitly centralizes
  ownership in two rule files rather than repeating the contract per
  consumer.
- **Owner and consumers**: as above.
- **Cost**: counted inside `always_loaded.claude_code` (16,879 tokens,
  baseline `always_loaded.claude_code.tokens`, part of the five always-on
  rules; see the always-on-rules row below for the itemized cost of the
  rule files themselves).
- Rationale: this candidate is delivered, not pending. The epic body's
  one-line description ("stop terminal runs from manufacturing more work")
  is satisfied by merged PRs and an accepted ADR, so `KEEP` records the
  already-shipped mechanism rather than treating it as open work.

### #5420 and #5421, generated-state separation

- Class: `EXPERIMENT`
- Owner: `.claude/lib/paths.py` `resolve_artifact_root` (the live write
  path #5420 targets for redirection)
- Consumers: `.claude/skills/chaos-experiment/scripts/generate_experiment.py`,
  `.claude/skills/retrospective/scripts/run_retrospective.py`, and
  `.claude/skills/retrospective/scripts/extract_evidence.py` (found by
  `grep -rl resolve_artifact_root .claude/skills/`, the callers that
  actually write, as opposed to `artifact_dir`, the read-only sibling)
- Evidence: `.claude/lib/paths.py:24` reads "artifacts to a consumer-side location, defaulting to `<cwd>/.agents/<subdir>`." `.claude/lib/paths.py:195` defines
  `resolve_artifact_root`, and its docstring at `:198` repeats "The
  default root is `<cwd>/.agents`." `git branch -r | grep 5420` returns
  six unmerged branches (`codex/5420-a-paths`, `codex/5420-b-prompts`,
  `codex/5420-c-gate`, `codex/5420-d-consumers`, `codex/5420-e-docs`,
  `codex/5420-project-toolkit-write-targets`); `git ls-tree -r origin/main
  --name-only | grep -c '^\.project-toolkit'` returns `0`; `gh issue view
  5420` and `gh issue view 5421` both state `OPEN`.
- Rationale: this is a relocation, not a deletion. #5420 redirects a live
  write target (`.agents/**`) to a new root (`.project-toolkit/**`); no
  evidence in this ledger shows any byte is dropped rather than moved, so
  `DELETE` overstates it. Six unmerged branches against zero adoption is
  evidence the current single-PR approach is not converging, but it is not
  evidence the underlying redirect has no value. `EXPERIMENT`, with the
  bounded ablation #5420's own scope already implies: land the redirect
  for one write-target subtree (for example the three consumers named
  above) rather than all of `.agents/**` at once, then report bytes
  actually removed from `.agents/**` against bytes moved to
  `.project-toolkit/**`. `DELETE` applies only to whatever that
  measurement shows dropped outright (stale generated state with no
  surviving consumer), not to the relocated majority. #5421 stays blocked
  by #5420 in either case ("Blocked by #5420... Do not begin destructive
  moves until #5420 has redirected all live project-toolkit writes").
- **Measurement posted, 2026-09-11** (`gh issue view 5420` latest comment,
  taken on `main` at `4cfd04970`, tracked files only, per-write-target
  table across `sessions/*.json`, `sessions/handoffs/`, `memory/episodes/`,
  `qa/`, `analysis/`, `metrics/`, `eval-results/`, `planning/`,
  `pr-checks/`, `scratch/`, `checkpoints/`): a move would **DELETE 1 file
  and 0 bytes** (`checkpoints/.gitkeep`, the only entry classed `DEAD`),
  **MOVE about 5.9 MB across 1,166 live files** (handoffs, episodes, qa,
  metrics, eval-results, planning, pr-checks; at least 14 reader
  `file:line` sites to re-point), and **leave about 12.7 MB of history**
  (top-level session logs, `analysis/`) that the epic's non-goals protect
  and that several validators still read. The issue's own reading: "this
  issue as written is relocation, not subtraction... it earns no
  release-gate credit. The one honest DELETE is `checkpoints/`." This
  cohort's PR independently deleted that one honest DELETE
  (`.agents/checkpoints/.gitkeep`, commit `cf4af2849`, see the Cohort 2
  deletions section below) before this measurement was read, so the
  measured DELETE line item and this cohort's item 11 are the same file.
  Classification stays `EXPERIMENT`: 1,166 files and 12.7 MB remain
  unresolved relocation/retention questions this measurement does not
  settle on its own.

### #5436, fan-out cap

- Class: `DELETE`
- Owner: N/A, both issues closed
- Consumers: N/A
- Evidence: `gh issue view 5436` state `CLOSED`. `gh issue view 5651`
  (`decision(orchestration): where does the fleet fan-out cap live, harness
  setting or repo-owned dispatcher`) state `CLOSED`, body: "Option A.
  Harness setting... Zero code in this repository... #5436 becomes a
  feature request against the CLI."
- Rationale: #5651 resolved the blocking decision for #5436 in favor of
  Option A (harness setting, not a repository-owned dispatcher), and both
  issues are closed. `DELETE` from this repository's scope: the fix routes
  to the CLI vendor, not to `ai-agents` code, so there is no repository
  mechanism left to classify `KEEP`/`MERGE`/`EXPERIMENT` against. Files
  removed in this repository: 0. The mechanism never existed here (#5651:
  "There is no dispatcher, no queue, and no worker pool in this repository
  to add a cap to"), so this row is excluded from any deletion tally the
  release report totals; `DELETE` here records "no repository mechanism to
  retain," not "a mechanism was removed."

### #5241 / ADR-100, items 1 through 6

ADR-100 names six items across five work streams (`#5241`'s Work items 1-5,
plus item 6 tracked separately per ADR-100's Decision). One row per item
per this ledger's per-candidate granularity, since the items have
different owners and states.

#### Item 1: commit-ceiling enforcement (both sites)

- Class: `DELETE` (already delivered)
- Owner: ADR-099 (`.project-toolkit/architecture/ADR-099-remove-commit-limit-bypass-gate.md`)
- Consumers: `scripts/validation/pr_commit_count.py`,
  `scripts/validation/git_hook_policy.py` `_check_commit_limit`,
  `scripts/ci/enforce_pr_validation.py`
- Evidence: PR #5234 (`fix(ci): remove the commit-limit-bypass gate`),
  merge commit `3487d2f694ce45f1aed3028c51c935ec10b552d0`, state `MERGED`,
  closes #5233.
- Separately, `scripts/validation/pr_commit_count.py:73-74` (read this
  session) reads: "Advisory only (issue #5233): neither threshold blocks
  a push or a merge." No `BLOCK_THRESHOLD` or `MAIN_MERGE_BLOCK_THRESHOLD`
  symbol remains in the file (grep for both names in that file returns
  nothing).
- Rationale: fully delivered and merged. `DELETE` records that the blocking
  mechanism itself is gone (both sites advisory-only), matching this
  ledger's convention of recording already-completed removals rather than
  reopening them.

#### Items 2-4: atomic-commit cap, scope check, `SKIP_SCOPE_CHECK`

- Class: `DELETE` (already delivered)
- Owner: PR #5723
- Consumers: `scripts/validation/git_hook_policy.py` `check_atomic_commit`,
  `scripts/detect_scope_explosion.py`, `.claude/rules/universal.md`
- Evidence: PR #5723 (`refactor(hooks): demote atomic-commit and scope
  ceilings to advisory (ADR-100 items 2 to 4)`), merge commit
  `efdfe5b3190340e363737ec92033da720fc259c0`, state `MERGED` (this is this
  branch's `main` HEAD, `git log --oneline -1` on `origin/main`).
  `.claude/rules/universal.md:30` (read this session): "5. **Atomic commits
  (advisory)**. Keep commits to five or fewer authored files... `check_atomic_commit`
  reports over the limit and does not block." `scripts/detect_scope_explosion.py:51`
  still defines `BLOCK_THRESHOLD = 50` but the symbol now only sizes a
  progress bar and an advisory message (`:411-414`, `:464-466`); `grep -n
  SKIP_SCOPE_CHECK scripts/detect_scope_explosion.py` returns only the
  file's own historical-removal comment at line 9 ("the former
  SKIP_SCOPE_CHECK bypass no longer exists").
- Rationale: delivered by the PR merged onto this branch's `main`. `DELETE`
  records the removed blocking behavior and the removed bypass flag.

#### Item 5: `post_qa_code_changes` rebind churn

- Class: `DELETE`
- Owner: `.claude/lib/qa_report.py`
- Consumers: QA rebind workflow
- Evidence: `.claude/lib/qa_report.py:294-311` (read this session)
  documents that the walk "used to pass" `-m` and was replaced by
  `--first-parent` combined with `--cc` (issue #5064), with a documented
  ancestry check and an all-parent fallback only for an off-chain QA
  commit. `grep -n "\-m \|diff-merges\|git log --format"
  .claude/lib/qa_report.py` returns no unconditional `-m` call and no
  `--diff-merges=combined`/`-c` flag, confirming the naive construct
  #5241 item 5 describes ("Replace `-m` with `-c`") is absent from the
  file.
- Rationale: `DELETE`, not a deferral. The epic's Disposition contract
  names `DELETE` for "requirement obsolete or unreachable," and that is
  exactly this row: the specific fix #5241 item 5 proposes targets code
  that no longer exists in that shape. The file already solved a related,
  more general problem (#5064's stale-rebind defect) with a different
  mechanism (`--first-parent --cc` plus an ancestry check) before this
  cohort started. There is nothing left in `qa_report.py` for #5241 item
  5's proposed `-m`-to`-c` edit to apply to.
- **Status, confirmed obsolete on #5241** (2026-09-11 comment, read this
  session): "Item 5 triage, 2026-09-11: the rebind churn no longer occurs,
  so item 5 is obsolete rather than pending." Evidence cited there:
  `.claude/lib/qa_report.py:286-336` walks `--first-parent --cc` on the
  first-parent chain and falls back to `-m` only off-chain; "Measured on
  the last 40 merged PRs: **0 commits** whose headline matches a rebind,
  QA-evidence, or session-evidence refresh pattern." One residual gap is
  named and explicitly out of this item's scope: the `-m` fallback at
  `qa_report.py:335` can still over-report if a QA commit falls off the
  first-parent chain (ADR-100 lines 279-293); nothing in the last 40
  merges shows it recurring.

#### Item 6: push-ceiling telemetry re-measure

- Class: `EXPERIMENT`
- Owner: issues #5238, #5239 (per PR #5234's body, "Refs #5238, #5239")
- Consumers: any future re-confirmation of ADR-099/ADR-100's retirement
  decision
- Evidence: PR #5234 body: "Refs #5238... 90-day re-measure follow-up
  (ADR-099/ADR-100 confirmation trigger)... Refs #5239... Push-ceiling
  telemetry follow-up (ADR-099/ADR-100 Decision item 6)."
- Rationale: `EXPERIMENT`, not a deferral. This is a bounded, time-gated
  measurement, exactly the shape the epic's Disposition contract reserves
  for `EXPERIMENT` ("value is genuinely uncertain and a bounded ablation
  can decide it"): #5238/#5239 own a 90-day telemetry window that decides
  whether the retired commit-ceiling stays retired or the data shows a
  case for reinstating some form of it. The ablation is already scoped by
  its owning issues; this row records that it has not concluded, not that
  it is out of this cohort's scope.

### Duplicate pre-push ratchet execution

- Class: `KEEP`
- Owner: `scripts/validation/pre_pr_sequence.py`
- Consumers: `lefthook.yml` pre-push hook, `pre_pr.py` (direct invocation),
  CI
- Status: removed on 2027-01-01 (ADR-135). Pre-push no longer runs `pre_pr.py`, so no gate can run twice in one push. The fields below describe the mechanism until that date.
- Evidence: `run_all_validations` in `scripts/validation/pre_pr_sequence.py` read `fast_stage_ran` and skipped with `continue`.
  `lefthook.yml` set `AI_AGENTS_PRE_PR_FAST_STAGE_RAN: "1"`.
  `tests/validation/test_pre_pr_sequence_registry.py` defined `FAST_STAGE_DUPLICATES`.
  The set named Unreachable Code Detection, Unused Argument Detection, Import Boundaries, and Em/en-dash Prohibition (2027-01-01, ADR-135); Planning Artifacts was deleted on 2026-12-25; Count Ratchets moved to `CI_OWNED_GATES` on 2026-11-27 (ADR-104), and CI owns it.
  The same file defined `TestFastStageDeferral`.
- **Current outcome protected**: the four fast-stage lefthook jobs
  (`python-unreachable-statements`, `python-unused-arguments`,
  `import-boundaries`, `dash-prohibition`) do not re-run a second
  time inside the same pre-push hook invocation via `pre-pr-validation`.
- **Evidence failure occurs**: the duplicate-run defect was real (see the
  corrected Serena memory,
  `.serena/memories/ci/ci-pre-push-wall-clock-is-python-tests.md`, "The
  same work runs twice in one hook" section, measured 2026-08-19), and is
  now fixed: `TestFastStageDeferral.test_flag_defers_exactly_the_duplicate_gates`
  asserts the emitted gate set excludes exactly `FAST_STAGE_DUPLICATES`
  when the env flag is set.
- **Why simpler insufficient**: removing the fast-stage lefthook jobs
  entirely (instead of skip-on-duplicate) would lose their parallelism
  inside the pre-push hook; removing `pre-pr-validation`'s own copies
  entirely would break the standalone `uv run python
  scripts/validation/pre_pr.py` path, which does not set
  `AI_AGENTS_PRE_PR_FAST_STAGE_RAN` and must still run all gates (the
  lefthook.yml comment on the `pre-pr-validation` job states this directly:
  "A direct pre_pr.py run leaves this unset and runs all gates").
- **Owner and consumers**: as above.
- **Cost**: `gate_budget.seconds_by_hook.pre-push` in the baseline is
  3,450.0 seconds; this mechanism is what keeps that figure from including
  a second run of the five duplicated gates.
- Rationale: this row is REQ-022's motivating example (AC-03). It was
  already fixed by PR #5418 (`perf(hooks): consolidate pre-push ratchets`,
  merge commit `4e33c4baa0b070ef35ffe4b491fcd9ff16d49223`, state `MERGED`)
  before this ledger was written; recording it `KEEP` here, rather than
  proposing a fourth deletion PR, is exactly the failure this ledger exists
  to prevent (see REQ-022 Q2).

### Five always-on rules: `builder-ethos`, `claude-model-patches`, `search-before-building`, `universal`, `voice`

- Class: `KEEP` (one shared row; the five files are identically justified)
- Owner: `.claude/rules/{builder-ethos,claude-model-patches,search-before-building,universal,voice}.md`
- Consumers: every Claude Code session (always-loaded, per the baseline's
  `always_loaded.claude_code.files` list); mirrored to every Copilot
  session via `.github/instructions/*.instructions.md`
- Evidence: baseline JSON `dimensions.always_loaded.claude_code.files`
  lists exactly these five rule files plus `.claude/CLAUDE.md`, `AGENTS.md`,
  `CLAUDE.md`; `dimensions.policy_owners.always_on.claude_rules` lists the
  same five paths; `tests/validation/test_always_on_corpus_claims.py`
  (read this session) defines
  `test_doctrine_table_matches_measured_always_on_set`,
  `test_doctrine_always_on_figures_match_the_measured_mirror`, and
  `test_doctrine_largest_always_on_rule_matches_the_source_tree`
  (line 231, asserting `voice.md` is the largest always-on rule) as the
  guard that keeps doctrine prose and measured bytes in sync.
- **Current outcome protected**: branch discipline, PR/issue linkage,
  evidence-citation discipline, commit atomicity, dash prohibition
  (`universal.md`); task-completion termination and completion-tail
  wording (`builder-ethos.md`, `voice.md`); model-specific tool-selection
  and todo-discipline nudges (`claude-model-patches.md`); search-before-
  build discipline (`search-before-building.md`).
- **Evidence failure occurs**: `test_always_on_corpus_claims.py`'s battery
  of tests exists specifically because these files' doctrine prose has
  drifted from measured reality before; the tests are the mechanism that
  catches recurrence.
- **Why simpler insufficient**: these are prose policy, not code; there is
  no simpler mechanism than a loaded instruction file for content that must
  bind every session unconditionally (branch discipline, no-secrets,
  no-force-push).
- **Owner and consumers**: as above.
- **Cost**: `always_loaded.claude_code.tokens` is 16,879 (baseline); this
  is also the epic's own release target
  (`release_targets[1]`, "always_loaded.claude_code.tokens... strictly
  below 16879"), so this ledger's `KEEP` classification does not exempt
  these five files from the release's own token-reduction gate. They are
  retained as a class; individual line-level reduction inside them remains
  in scope for the release gate, separately from this ledger's
  candidate-level disposition.
- Rationale: these are the five files a KEEP row is easiest to write for:
  every consumer, every failure mode, and every cost figure is directly
  measured in the baseline and guarded by an existing test file, which is
  exactly DR2's bar.

### Rule mirror trees, `.github/instructions` (30 files) and `src/copilot-cli/instructions` (24 files)

- Class: `KEEP`
- Owner: `build/scripts/generate_rules.py` (generator); canonical source is
  `.claude/rules/*.md`
- Consumers: Copilot CLI sessions (`.github/instructions/`), vendored
  Copilot CLI plugin installs (`src/copilot-cli/instructions/`)
- Evidence: `find .github/instructions -name '*.md' | wc -l` returns `30`;
  `find src/copilot-cli/instructions -name '*.md' | wc -l` returns `24`
  (both counted this session, matching baseline
  `policy_owners.rule_mirrors.github_instructions: 30` and
  `policy_owners.rule_mirrors.copilot_cli_instructions: 24`).
  `.claude/rules/canonical-source-mirror.md` (read this session) is the
  rule that governs this exact pattern: a mirrored surface must cite and
  quote the canonical source verbatim, or document a stricter/looser/
  different divergence. `build/scripts/generate_rules.py:24` ("Emit to
  ``.github/instructions/<name>.instructions.md``") is the generator that
  produces the `.github/instructions` tree from `.claude/rules/`.
- **Current outcome protected**: Copilot CLI sessions and vendored Copilot
  CLI plugin installs receiving the same rule content Claude Code sessions
  get, without a human or agent hand-editing either mirror out of sync
  with `.claude/rules/*.md`.
- **Evidence failure occurs**: `.claude/rules/canonical-source-mirror.md`
  exists specifically because a mirrored surface drifting from its
  canonical source is a real, named failure mode this repository guards
  against; the generator (`build/scripts/generate_rules.py`) is the
  enforcement mechanism, not merely documentation of intent.
- **Why simpler insufficient**: without generation, each of the 54
  mirrored files (30 + 24) would need independent hand-maintenance across
  two harnesses, which is exactly the duplicate-owner failure `MERGE`
  targets elsewhere in this ledger; a single generator with one canonical
  source avoids creating that failure in the first place.
- **Owner and consumers**: as above (`generate_rules.py` owner; Copilot
  CLI sessions and vendored plugin installs consumers).
- **Cost**: 54 generated files
  (`generated_historical.generated_projections.github_instructions.count:
  30` plus `policy_owners.rule_mirrors.copilot_cli_instructions: 24`)
  is the maintenance and portability cost measured; no
  additional always-loaded token cost beyond what the five always-on
  rules row already counts, since these are per-harness projections of
  that same content, not additional content.
- Rationale: this is not a duplicate-owner problem the epic's `MERGE`
  disposition targets. `MERGE` means "duplicate owners or representations"
  where a human or an agent could independently edit either copy and
  diverge; here, one script (`generate_rules.py`) owns generation and
  `canonical-source-mirror.md` is the rule that keeps the mirrors from
  becoming independently-authored duplicates. `KEEP`: the generator is the
  canonical owner, not the mirrors themselves. The five always-on rules
  row above already carries the primary KEEP justification for the
  content; this row exists so the epic-named "redundant... generated
  mirrors" clause has an explicit disposition rather than being silently
  folded into the rules row.

### `scripts/metrics/control_plane_baseline.py`

- Class: `EXPERIMENT`
- Owner: this cohort's sibling PR (branch `feat/5456-control-plane-
  baseline`, per this task's own instructions)
- Consumers: this ledger (reads its JSON/markdown output); any future
  baseline re-run
- Evidence: `baseline-53ffe92c2.json`'s `command` field records
  `scripts/metrics/control_plane_baseline.py` invoked with `--repo`, a
  local worktree path (elided here per this repository's path-
  normalization convention), `--json`, and `--markdown` writing to
  `.project-toolkit/metrics/control-plane-baseline-v0.7.0.json` and
  `.project-toolkit/metrics/control-plane-baseline-v0.7.0.md`. This script does
  not exist on this branch's `main`
  (`ls scripts/metrics/control_plane_baseline.py` fails on this worktree,
  confirming it ships only via the unmerged sibling PR); `grep -rn
  control_plane_baseline lefthook.yml scripts/validation/pre_pr_sequence.py
  .github/workflows/*.yml` returns nothing, confirming it is wired into no
  gate.
- Rationale: measurement-only tooling that produces this ledger's own
  input data, with exactly one consumer today (this ledger). `EXPERIMENT`,
  not `KEEP`: one consumer is not yet evidence of durable value, only of
  a single completed use. Bounded ablation: re-run the script at release
  close; if no second consumer beyond this ledger has appeared by then
  (no other document, gate, or script reads its JSON/markdown output),
  delete it. It carries no blocking cost either way (wired into no gate),
  so the ablation costs nothing beyond the re-run itself.

## Cohort 2 deletions, epic #5456 (this PR)

Eleven candidates from the 2026-09-04 ponytail audit
(`.project-toolkit/audit/2026-09-04-ponytail-audit-over-engineering.md`), re-verified
zero-reader on 2026-09-11 and deleted in this PR. Each row's evidence is the
audit finding number plus the zero-reader grep run in this session, not a
re-citation of the audit alone. `git diff --stat origin/main..HEAD` totals 68 files changed; of those, 56
are the tracked-file deletions this section itemizes below, summing to
26,508,890 bytes removed (measured via `git cat-file -s
origin/main:<path>` per deleted file, this session) across the ten
file-deleting items (the eleventh, `.qualityrc.json`, removes config
keys, not a file). The remaining changed files are dangling-reference
edits (allowlists, doc rows, a test's docstring count) itemized per row
below.

### Skillforge slide-deck PNGs (audit finding 1)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `.skillignore` line 11 already excludes `assets/images` from
  every skill install; a grep for each of the 13 basenames across
  `*.md`/`*.py`/`*.json`/`*.yml` in both trees returned zero hits this
  session. `build_all.py --check` showed no drift after the canonical
  `.claude/` tree was deleted while the `src/copilot-cli/` mirror still
  held all 13 files, confirming the skills generator does not prune a
  `.skillignore`-excluded path; the mirror was deleted directly rather
  than left to self-prune.
- Status: deleted in this PR. Files: 26 (13 per tree). Bytes: 26,389,306
  (measured via `git cat-file -s origin/main:<path>` per file, this
  session). Commits: `069d6e4a9`, `7b87c6d04`, `ca5b048f5` (canonical),
  `f89171f4a`, `8a833486c`, `70b738432` (mirror).

### `.diffray/` rules engine (audit finding 8)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: repo-wide grep found only the root-hygiene allowlist entry
  (`scripts/validation/git_hook_policy.py`), a `.markdownlint-cli2.yaml`
  ignore line, the same ignore line in `.claude/hooks/PreToolUse/
  markdownlint-safe-config.yaml`, and a `docs/project-structure.md` row;
  no workflow, hook, or script invokes a `diffray` binary. The mirror
  copy of the hook config (`src/copilot-cli/hooks/PreToolUse/
  markdownlint-safe-config.yaml`) and its `.claude/` source were left
  unedited: both are pinned by SHA-256 in
  `scripts/ci/validate_vendor_provenance.py` (`_PIN_CONFIG_SHA256`) and
  gated by `.github/workflows/vendor-provenance.yml`'s path filter, whose
  own docstring requires trust-anchor pin changes in a separate bootstrap
  PR. That one dead `.diffray/**` ignore line stays in those two files.
- Status: deleted in this PR. Files: 12 tracked files plus 3 dangling
  references removed (allowlist entry, root `.markdownlint-cli2.yaml`
  line, `docs/project-structure.md` row). Bytes: 61,317. Commits:
  `47fb03b93`, `81fa0d911`, `e03c6220c`.

### Root TypeScript island (audit finding 9)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: no root `package.json` or `tsconfig.json` covers `src/*.ts` or
  `src/transforms/`; `cli-smoke.yml`'s only `bun test` step sets
  `working-directory: packages/ai-agents-cli`, a sibling tree. Four docs
  described the files: ADR-107 (evidence sentence updated to past tense,
  with a self-review round appended to
  `.project-toolkit/critique/ADR-107-debate-log.md` to satisfy
  `adr-review-policy`), `src/AGENTS.md`, `tests/AGENTS.md`, and
  `.agents/governance/test-location-standards.md`; `docs/project-
  structure.md`'s row describing the same files was removed in the same
  pass since it was already touched this session for an unrelated row.
- Status: deleted in this PR. Files: 6 source/test files plus 5 docs
  edited. Bytes: 19,738. Commits: `031241100`, `b4875a763` (deletion),
  `c0cbfe3a1`, `c1b7788c3` (docs).

### One-shot migration scripts (audit finding 10)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `scripts/restructure_memories.py` (Serena memory
  topic-subdirectory migration) and `scripts/mutation_test_proc_group.py`
  (process-group timeout mutation harness) are both one-shot tools for
  finished migrations; grep found zero code callers, only two historical
  Serena memory prose mentions and one synthetic PR-body test fixture
  string, none of which executes the file.
- Status: deleted in this PR. Files: 2. Bytes: 19,829. Commit:
  `a55fe7e28`.

### Disabled droid workflows (audit finding 12)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: GitHub Actions never loads a `.disabled` workflow file; grep
  found only a `.github/AGENTS.md` Skip bullet documenting them and one
  historical session log.
- Status: deleted in this PR. Files: 2 plus the `.github/AGENTS.md` Skip
  bullet and workflow count updated. Bytes: 2,890. Commit: `a7f0e17a4`.

### `.baseline/coverage-thresholds{,.schema}.json` (audit finding 13)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: schema keys on `*.Tests.ps1`; `git ls-files '*.ps1'` returns
  zero files. Grep found only historical archive session logs.
- Status: deleted in this PR. Files: 2 plus the `.baseline` root-hygiene
  allowlist entry removed (directory now holds no tracked files). Bytes:
  1,665. Commit: `053ef3233`.

### `steering-matcher.skill` (audit finding 14)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: a PowerShell-generator build artifact carrying a "GENERATED
  FILE / Do not edit" header that `universal.md` MUST NOT item 5 forbids;
  `build_all.py --check` confirmed `generate_skills.py` does not recreate
  either copy, so both are stale hand-committed artifacts, not generated
  output.
- Status: deleted in this PR. Files: 2 (canonical and mirror). Bytes:
  858. Commit: `16b7933b2`.

### CodeQL suppressions (audit finding 15)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: 12 lines, all comments; grep found zero references from any
  workflow, and no invocation of the CodeQL Action reads this file.
- Status: deleted in this PR. Files: 1 plus the `.github/AGENTS.md`
  codeql row edited. Bytes: 351. Commit: `8cc91714d`.

### `.qualityrc.json` inert `warn`/`coupling.max` keys (audit finding 17)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `.claude/skills/code-qualities-assessment/scripts/assess.py:1522`
  reads only `thresholds["coupling"].get("min")`; grep found no `"warn"`
  read anywhere in the file. The two `templates/.qualityrc.json` copies
  already carried neither key, so only the root file needed the edit.
- Status: deleted in this PR (config keys, not a file). Files: 0. Keys
  removed: 10 (`warn` on 4 qualities x 2 scopes, plus `coupling.max` x 2
  scopes). Commit: `9e69f91c4`.

### `check_dual_priority_labels.py` (issue #2623, closed; not in the ponytail audit's 19 findings)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: issue #2623, which this validator served, is closed. It
  queries the GitHub API over the network and gates nothing in a diff,
  so `tests/ci/test_validation_scripts_are_reachable.py`'s own
  `_NO_CALLER` allowlist already recorded it as intentionally unwired.
  Removing it required correcting that test's docstring-count assertion
  from "two unreachable" to "one unreachable" (the test enforces this
  count against reality, not merely documents it).
- Status: deleted in this PR. Files: 2 (script plus its test) plus the
  reachability test's allowlist entry and docstring count. Bytes: 12,936.
  Commit: `350930e95`.

### `.agents/checkpoints/.gitkeep` (not in the ponytail audit; identified independently, corroborated by #5420's 2026-09-11 measurement)

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `.claude/hooks/PreCompact/invoke_compact_checkpoint.py:11`
  states no on-disk checkpoint artifact is written (ADR-082, issue
  #3217), so this directory has never had a writer. #5420's measurement
  above independently classes this same path `DEAD` and names it "the one
  honest DELETE" in that issue's relocation-vs-deletion table.
- Status: deleted in this PR. Files: 1 plus the
  `docs/project-structure.md` list entry removed. Bytes: 0. Commit:
  `cf4af2849`.

### Two exclusions held back this cohort

- Class: `EXPERIMENT` (HOLD)
- Owner: not this cohort
- Consumers: `.claude-mem/scripts/import_claude_mem_memories.py` (globs
  its sibling directory for the backup blob);
  `.agents/governance/MEMORY-MANAGEMENT.md:168` reads
  "`python3 .claude-mem/scripts/import_claude_mem_memories.py`" (documents
  the manual import invocation)
- Evidence, blob: `.claude-mem/memories/direct-backup-2026-01-03-1434-
  ai-agents.json` (audit finding 3) has a real reader by directory glob,
  not by filename, and a still-documented manual import procedure names
  it. Deleting the blob without first retiring that procedure would leave
  the documented command pointing at nothing.
- Status, blob: released 2026-10-24. Owner decision D21 (2026-10-24) retired
  the import procedure, and issue #5583 removed the blob, the importer
  script, its six test modules, and the import documentation in one PR.
  The blob stays in history, and this command restores it:

  ```bash
  git checkout 97ea576195 -- .claude-mem/memories/direct-backup-2026-01-03-1434-ai-agents.json
  ```

  (commit dated 2026-10-24, blob `5f1ef7d787a548cd3ca3f4723c656c5c81eedb6d`).
- Evidence, delete: `.project-toolkit/projects/v0.3.0/` and `v0.3.1/` (audit
  finding 7) were frozen history under this owner's stated convention of
  archiving rather than deleting completed project state. Reclassified
  `DELETE` in issue #5588: the owner confirmed deletion after a caller
  search found no live reader. Both directories and
  `tests/test_orchestrate_sh.py` are removed.
- Rationale: both are `EXPERIMENT`/HOLD, not `DELETE`, for the same
  reason different candidates get `EXPERIMENT` elsewhere in this ledger:
  the blocking fact is named and bounded (retire the import procedure
  first; confirm the archival convention with the owner) rather than
  open-ended. Neither was touched in this PR.

## Cohort 3 deletions and dispositions, epic #5456 (this PR)

### `rjmurillo-bot.yml`, disabled bot mention handler

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `gh api repos/rjmurillo/ai-agents/actions/workflows` shows
  the workflow `disabled_manually` since 2026-05-17 (four months), with
  no re-enable plan recorded in any issue, PR, memory, or retrospective.
  Renovate bumped `anthropics/claude-code-action` in it 12 times across
  11 days with zero effect (PRs #5458 through #5732), since a disabled
  workflow never runs the bumped action.
- Status: deleted in this PR. Files: 1. Bytes: 2,736. Commit: `704e75111`.
- Note: ADR-101 line 267 lists five `pull_request_target` workflows as of
  its decision date; that list is historical, three remain after this
  cohort, and the record is left unedited on purpose.

### `auto-assign-reviewer.yml` and `assign_bot_reviewer.py`, dead trigger source

- Class: `DELETE`
- Owner: this cohort
- Consumers: none
- Evidence: `.github/scripts/assign_bot_reviewer.py`'s own module
  docstring states that routing the review request through the job's
  own `GITHUB_TOKEN` "would silence the bot review it exists to start",
  because `rjmurillo-bot.yml` triggers on `pull_request_target:
  review_requested`. The workflow's only purpose is firing that trigger.
  With `rjmurillo-bot.yml` deleted, the workflow, its script, and the
  script's test are a dead compatibility shell under the epic's gate 8.
- Status: deleted in this PR. Files: 3 (workflow, script, test). Bytes:
  18,975 (2,966 + 7,186 + 8,823, measured via `git cat-file -s` per
  file, this session). Commit: `704e75111`; dangling-reference cleanup
  in `8bf37392c` and `43136599a`.
- Note: `auto-assign-reviewer.yml` was `active` on GitHub at deletion time;
  its only consumer was the disabled handler, so the deletion stops a live
  no-op, not a live behavior.

### `pr-maintenance.yml`

- Class: `KEEP`
- Owner: `rjmurillo`
- Consumers: every contributor PR (automated conflict resolution and
  comment triage)
- Evidence: issue #4607 state `OPEN` (BOT_PAT identity mis-issuance);
  workflow disabled 2026-08-15 after five consecutive hourly runs
  exited 3 from `invoke_pr_comment_processing.py`.
- **Current outcome protected**: automated conflict resolution and
  comment triage across up to 20 PRs per hour, against a measured 294
  PRs opened or updated in the trailing 14 days per ADR-101's PR-volume
  citation.
- **Evidence failure occurs**: PR volume (294 / 14 days) exceeds what
  manual triage absorbs without a backlog; the workflow's own five
  consecutive exit-3 failures on 2026-08-15 are why it is disabled
  rather than deleted.
- **Why simpler insufficient**: manual triage does not scale to the
  measured PR volume; a scheduled or on-demand human pass would still
  need the same conflict-detection and comment-classification logic
  this workflow already carries.
- **Owner and consumers**: as above.
- **Cost**: about 98 KB of scripts and tests idle while the workflow
  stays disabled.
- Rationale: re-enable after #4607 resolves the BOT_PAT identity issue,
  or record the pause as a deliberate decision if #4607 stalls further;
  not a candidate for deletion while its protected outcome (PR triage at
  scale) has no cheaper substitute.

### Always-on rule subtraction: `claude-model-patches.md` nudge sections

- Class: `MERGE` (consolidated into the build, test, plan, and ship skills; the always-on copy is gone; the owner waived the eval for text that survives in a skill)
- Owner: not assigned
- Consumers: every Claude Code session in this repository (always-loaded
  rule content)
- Evidence: `claude-model-patches.md`'s "Todo-list Discipline", "Think
  Before Heavy Actions", and "Dedicated Tools Over Bash" sections
  (3,740 bytes, about 980 tokens per harness) overlap in intent with the
  gstack skill preamble's equivalent nudges (todo discipline, heavy-action
  preambles, tool preference), a redundancy this cohort's research
  surfaced rather than an epic-named candidate.
- Bar to clear, quoted from
  `.claude/skills/context-optimizer/references/rule-audit-procedure.md`:
  Step 0a requires "Write down the decision rule in plain text" before
  any scored run, for example "I will accept a progressive-disclosure
  recommendation if and only if `description` ties or beats `full` in
  at least 3 of 4 runs, with no run showing `full` beating"; Step 1 runs
  `eval-rule-activation.py` against `--model claude-opus-5` then "Repeat
  with `--model gpt-5.6-sol`. Run both, always. They disagree, and the
  disagreement is the point." The procedure's own calibration precedent
  (line 233) is eight runs total, followed by adversarial review, then
  `model-context-doctrine.md` and `canonical-source-mirror.md` updated
  to reflect the result.
- Blocker: no scenario file exists yet under
  `tests/evals/rule-scenarios/` for this candidate, and the eight runs
  the procedure requires are paid (Copilot CLI credits or API spend);
  neither has been run this session.
- Status: moved in PR (this branch): text lives in build, test, plan,
  ship; always-on bytes fell by 5,951 at the mirror. Epic #5456 M4
  PR1 executed the mechanical move (ADR-108 partial into
  build/test/plan/ship) without running the eight-run eval bar above.
  That bar still gates cutting the text outright; it does not gate
  relocating it out of the always-on set into the skills that use it.
  `review` was excluded on coordinator review: it is a read-only
  reviewer, so todo-list and heavy-action nudges have no consumer
  there, and the skill's 24,576-byte Copilot-mirror ceiling left only
  1 byte of headroom after the earlier draft's `resources/` pointer,
  a landmine for the next edit. No `resources/claude-model-patches.md`
  exists for `review`; it stays outside this move.
  `scripts/validation/instruction_budget.py` measured the `.md`
  always-on mirror at 56,863 bytes before and 50,912 bytes after
  (5 rules to 4).

### Always-on rule subtraction: `search-before-building.md`

- Class: `MERGE` (folded into the `programming-advisor`, `memory-search`, and `memory-gate` skills as `references/*.md` files; the always-on copy is gone; the owner waived the eval for text that survives in a skill)
- Owner: not assigned
- Consumers: every Claude Code session in this repository (always-loaded
  rule content)
- Evidence: `search-before-building.md`'s "When To Apply", "The Three
  Layers", and "Quick Self-Review" sections moved to
  `.claude/skills/programming-advisor/references/search-before-building.md`;
  "Where To Search" moved to
  `.claude/skills/memory-search/references/where-to-search.md`; "The
  Contradiction Log" moved to
  `.claude/skills/memory-gate/references/contradiction-log.md`. Each
  destination `SKILL.md` gained one pointer line to its new reference file.
- Bar to clear: the same eight-run eval bar named in the
  `claude-model-patches.md` row above
  (`.claude/skills/context-optimizer/references/rule-audit-procedure.md`
  Steps 0a and 1); not run this session.
- Blocker: no scenario file exists yet under `tests/evals/rule-scenarios/`
  for this candidate, and the eight paid runs the procedure requires have
  not been run.
- Status: moved in PR (M4 PR2, this branch): text lives in
  `programming-advisor`, `memory-search`, and `memory-gate`. That bar still
  gates cutting the text outright; it does not gate relocating it out of
  the always-on set into the skills that search before building.
  `scripts/validation/instruction_budget.py` measured the `.md` always-on
  mirror at 50,912 bytes before and 43,895 bytes after (4 rules to 3).

### Always-on rule subtraction: `voice.md` Writing Style, Completeness Principle, Confusion Protocol

- Class: `MERGE` (folded into the `spec`, `plan`, `review`, and `autoplan` skills; the always-on copy is gone; the owner waived the eval for text that survives in a skill)
- Owner: not assigned
- Consumers: every Claude Code session in this repository (always-loaded
  rule content)
- Evidence: `voice.md`'s "Writing Style" (with "User-Turn Override"),
  "Completeness Principle: Boil the Lake" (with "Completeness Scores"),
  and "Confusion Protocol" (with "Unattended runs") sections moved to
  three ADR-108 partials
  (`templates/skills/partials/writing-style.mustache`,
  `completeness-scores.mustache`, `confusion-protocol.mustache`),
  rendered into `spec` and `plan`. `review` and `autoplan` are not
  template-owned, so the same text is hand-copied into
  `.claude/skills/review/resources/writing-style.md` (Writing Style and
  Completeness Scores only; a reviewer does not run the Confusion
  Protocol) and
  `.claude/skills/autoplan/references/writing-style-and-confusion-protocol.md`
  (all three sections). Each destination `SKILL.md` gained one pointer
  line to its new reference file.
- Bar to clear: the same eight-run eval bar named in the
  `claude-model-patches.md` row above
  (`.claude/skills/context-optimizer/references/rule-audit-procedure.md`
  Steps 0a and 1); not run this session.
- Blocker: no scenario file exists yet under `tests/evals/rule-scenarios/`
  for this candidate, and the eight paid runs the procedure requires have
  not been run.
- Status: moved in PR (M4 PR3, this branch): text lives in `spec`, `plan`,
  `review`, and `autoplan`. That bar still gates cutting the text
  outright; it does not gate relocating it out of the always-on set into
  the skills that ask questions and score options. `builder-ethos.md`'s
  two citations of "the Confusion Protocol in `voice.md`" were retargeted
  to name the spec, plan, and autoplan skills instead.
  `scripts/validation/instruction_budget.py` measured the `.md` always-on
  mirror at 43,895 bytes before and 38,542 bytes after (still 3 rules:
  `voice.md` shrank from 19,748 to 14,329 bytes at source and stays the
  largest always-on rule, 130 bytes ahead of `builder-ethos.md`). Review
  on PR #5776 found that headless runs of any skill need the Unattended
  runs clause, so that clause returned to `voice.md` as its own section;
  the copies inside the skills stay.

### Always-on rule subtraction: `builder-ethos.md` Decision Procedure, Task Completion Contract Forming/Reactivation

- Class: `MERGE` (folded into the `autoplan` and `avoiding-manufactured-work` skills; the always-on copy is gone; the owner waived the eval for text that survives in a skill)
- Owner: not assigned
- Consumers: every Claude Code session in this repository (always-loaded
  rule content)
- Evidence: `builder-ethos.md`'s `## Decision Procedure` section (six
  numbered steps plus closing sentence) moved verbatim to
  `.claude/skills/autoplan/references/decision-procedure.md`, with a new
  read instruction next to autoplan's existing Confusion Protocol
  pointer. `builder-ethos.md`'s `### Forming the contract` and
  `### Reactivation` subsection bodies (under `## 4. Task Completion
  Contract`) moved verbatim into
  `templates/skills/avoiding-manufactured-work.SKILL.md.tmpl` as two new
  `## Forming The Contract` and `## Reactivation` sections placed right
  after its existing Disposition Procedure section; the template's two
  internal references to "that same builder-ethos rule" were reworded to
  point at those sections instead. `builder-ethos.md` keeps the `## 4.
  Task Completion Contract` heading and its `### Precedence`, `###
  Finding disposition`, and `### Terminal predicate` subsections
  unchanged, and keeps the `### Reactivation` heading (test-pinned) and
  the phrase "frozen task contract" elsewhere in the file; both cut
  subsections were replaced with a one-sentence pointer to their new
  home.
- Bar to clear: the same eight-run eval bar named in the
  `claude-model-patches.md` row above
  (`.claude/skills/context-optimizer/references/rule-audit-procedure.md`
  Steps 0a and 1); not run this session.
- Blocker: no scenario file exists yet under `tests/evals/rule-scenarios/`
  for this candidate, and the eight paid runs the procedure requires have
  not been run.
- Status: moved in PR (M4 PR4, this branch): text lives in `autoplan`
  and `avoiding-manufactured-work`. That bar still gates cutting the
  text outright; it does not gate relocating it out of the always-on set
  into the skills that walk the procedure and classify the finding.
  `scripts/validation/instruction_budget.py` measured the `.md`
  always-on mirror at 38,542 bytes before and 36,847 bytes after (still
  3 rules: `builder-ethos.md` shrank from 14,199 to 12,504 bytes at
  source, and `voice.md` stays the largest always-on rule, now 1,825
  bytes ahead of `builder-ethos.md` instead of 130).

### Business-strategy skill (optional pack)

- Class: `KEEP`
- Owner: rjmurillo
- Consumers: opt-in installs of the `business` pack
  (`docs/installation.md:143`, `docs/skill-reference.md:160`); users
  outside this repository's history.
- Current outcome protected: customer discovery, positioning, pricing,
  sales, and growth frameworks for the founder-facing install.
- Evidence the outcome is demanded: owner statement on issue #5456,
  2026-09-11: skills and agents are `KEEP` while they exist, because
  development also happens in environments this repository cannot observe
  and local activation counts are blind to them.
- Why a simpler mechanism is insufficient: no other skill carries this
  content; retention will be re-evaluated with telemetry or another
  cross-environment signal, not with local history.
- Cost: 8,625 bytes shipped opt-in; zero always-on cost.
- Status: `KEEP` by owner policy.

### Skill-activation proxy (measurement note, withdrawn as a basis)

- Class: note, not scored
- Owner: this cohort
- Consumers: none
- Evidence: a strict-form regex over session logs, episodes, and merged
  PR bodies on one machine found 2 skills with zero hits and 21 with one
  or two. The owner ruled on 2026-09-11 (issue #5456) that this is not a
  deletion basis: it sees one machine, and development also happens in
  environments this repository cannot observe. Skills and agents are
  `KEEP` while they exist; retention is a later, telemetry-backed
  decision.
- Status: withdrawn. No skill or agent row derives a class from it.

## Release gate status

| # | Gate | Status | Evidence / blocker |
|---|---|---|---|
| 1 | Canonical behavior owners decrease from the pinned baseline | Not met, regressed (superseded 2026-11-06) | Owner decision 2026-11-06 chose option C (redefine the gate); under the redefinition the count still regresses, 334 against 301 at `3e9f30aaa1`, and Abort-if clause 1 tripped for owners. See "Re-measurement, 2026-11-06". The text below is the historical 2026-09-16 and 2026-09-28 record, when the gate held: Re-measured whole-tree at `4e0e8eec8` with the same script that produced the baseline, not by recounting the one category a PR touched: canonical owner total 412 to 407. Components that moved: rules 30 to 28 (`claude-model-patches.md` and `search-before-building.md` folded into skills in M4 PR1 and PR2), validators 99 to 98, workflows 58 to 56 (`rjmurillo-bot.yml`, `auto-assign-reviewer.yml`). Unchanged: agents 31, skills 111, hook files by event 7, lefthook jobs 76. The script recomputes its target from the measured total and now emits `"strictly below 407"`, which is the next release's figure to beat, not this one's. Re-measured 2026-09-28 at `7bc260179`: 411, still below 412 but up 4 from 407 because validators rose 98 to 104; see "Re-measurement, 2026-09-28". |
| 2 | Always-loaded instruction tokens decrease for every supported harness | Checked | Every supported harness decreased at `4e0e8eec8`, so the gate needs no harness-specific exception. Claude Code 16,879 to 11,676 estimated tokens (63,290 to 43,386 bytes), Copilot 17,281 to 12,007 (64,595 to 44,504 bytes), Codex 965 to 953 (2,999 to 2,950 bytes). The always-on rule set went five files to three: `builder-ethos.md`, `universal.md`, `voice.md`. Codex moves least because its always-loaded surface is `AGENTS.md` alone, which the M4 folds never touched; its 12 tokens come from the three commits that did edit that file since the baseline (PRs #5723, #5753, #5792). |
| 3 | Required local-gate p95 does not regress | Not met on the literal comparison (2026-11-10). Pre-commit holds. | Measured 2026-11-10 with `scripts/metrics/gate_latency.py`, n=20 per capture, nearest-rank p95, 48-CPU shared host, python 3.14.8. Pre-push (python class) at `5fbdfd238b`: p50 106.15s, p95 201.73s, min 100.93s, max 245.58s. The recorded reference is the worst observed pre-push run across classes, 128.21s (hooks class; python class 124.11s), n=2, 4-CPU container, `1251644dd`, so p95 201.73s is higher and the gate is not met as written. Pre-commit holds: python p50 5.56s, p95 5.92s, max 6.02s against a reference worst of 7.22s; markdown p50 6.13s, p95 6.84s, max 7.23s against 9.82s. ADR-104's 300s pre-push ceiling holds (max 245.58s). The comparison is not like for like: the reference is a worst-of-2 on another machine with load unrecorded, and this run had 8 of 20 repetitions at 143.54s to 245.58s with the other 12 between 100.93s and 107.13s. The one-minute load before a repetition does not separate the two groups (repetition 0 ran at load 27.29 and took 107.1s). The cause of the tail is not isolated; `pre-pr-validation` carries most of it (p50 91.66s, p95 186.13s, max 228.31s). `python-tests` ran p50 55.82s against 6.74s in the 2026-10-23 record; a cold testmon cache in this fresh worktree is the likely cause (inferred: the worktree's `.testmondata` file first appears after the capture). The same-host n=20 record at `c5fc0f5bec` (2026-10-23, load 3.26) reads p50 134.88s, p95 135.76s, so the median fell and the p95 rose. The act exclusion is closed for one workflow: `workflow-local-run`, full act path on `yaml-lint.yml`, timed directly (the sampler's workflows class cannot reach act): n=20 counted of 30 attempts, p50 78.71s, p95 84.86s, max 90.70s at `3abb246c3c`; 8 attempts were excluded because another act process held act's port and the job exited 0 without running the workflow. Standalone `act` v0.2.97 (archive sha256 `67b4976a56f33ea7870b798912e738ec44eef38e7578ae7b532f2def1c73a5ad`, verified against the release `checksums.txt`) is installed in `~/.local/bin`; the hook uses the `gh act` extension v0.2.89. Records: `.project-toolkit/metrics/gate-latency-2026-11-10/`. Declared ceilings at `5934169149`: pre-push 3,330s, pre-commit 5,815s. Historical record before this measurement: The baseline's "no sampler exists" exclusion is answered: `scripts/metrics/gate_latency.py` (REQ-027) now measures a real hook, and `.project-toolkit/metrics/gate-latency-v0.7.0.md` carries the figures at commit `1251644dd` on a 4-CPU container. Worst observed: pre-push 128.21s against a declared 3,330s, pre-commit 9.82s against a declared 6,230s. ADR-104's 300s pre-push target and its 60s pre-commit placeholder both hold, at 43 and 16 percent. Structural evidence is complete: `lefthook.yml` between `53ffe92c2` and `659097d6d` differs by exactly one removed block, `retrospective-policy` (2m, pre-push, PR #5803), with no job added and no surviving `timeout:` raised, so the declared pre-push ceiling fell 3,450s to 3,330s. That bounds the declared ceiling and not latency, which is why this row does not read "Checked": 50 commits and 1,999 changed files separate the two SHAs and test files grew 1,031 to 1,174, so a surviving job can have slowed with no job added. A paired capture at `53ffe92c2` was attempted on the same machine in an external worktree and could not produce a comparable number: that tree is 50 commits behind `main`, its count ratchets evaluate against a base that has moved, and the piped hook aborts after 9 jobs. Recorded per REQ-027 AC-15 as a first reference rather than a met gate; the comparison that decides it is the next release's measurement against this one, which is now possible. Two named exclusions: `workflow-local-run` is unmeasured (needs `act` and a container runtime, neither present), and no p95 is reported at n=2 and n=3. Read against gate 3's own wording, ADR-104's 300s figure is "a ceiling, not a goal", so the distance below it is not a surplus to spend: `ci-scripts.md` MUST-16 and ADR-104's "Neither target is enforced at runtime" both hold that a `timeout:` is sized for a loaded host, and the sampler records no load average, so nothing measured here bounds any job under contention. Dividing each cap by its worst observed run puts `pre-pr-validation` at 2.6x (4m cap, 93.80s) and `count-ratchets` at 3.8x, with every other pre-push job above 8x and most above 60x. MUST-16's own recorded standalone-to-in-push gap on one machine was near 14x. So the actionable direction from this measurement is that `pre-pr-validation` may be capped too low, not that any cap is too high; it is piped, so the jobs after it do not run when it dies. Choosing a replacement cap needs a measurement under load, which the instrument cannot yet take. |
| 4 | No new agent/skill/rule/hook/validator/workflow/ADR/registry lands unless it removes or consolidates | Met: two named exceptions (`control_plane_baseline.py`, `gate_latency.py`), owner decision 2026-10-04; six `KEEP` rows | **Owner decision, 2026-10-04 (D32):** the owner accepted `scripts/metrics/control_plane_baseline.py` and `scripts/metrics/gate_latency.py` as the two named exceptions to this gate, because measuring tools make the reduction claim provable. The arguments below record the grounds. **First exception, `control_plane_baseline.py`.** This PR alone (four markdown files plus two memory edits) adds no agent, skill, rule, hook, validator, workflow, ADR, or registry. But its sibling PR #5725 lands `scripts/metrics/control_plane_baseline.py` and `scripts/ci/lefthook_budget_model.py` alongside three spec files and four test files, and removes nothing, so release scope is not clean against this gate. Named exception, argued against the epic's Abort-if clause 3 (forbidding "a new registry, evaluator, ratchet, or governance layer before deleting the mechanism it was meant to simplify"): `control_plane_baseline.py` is measurement-only, exits 0 for any metric value (not a pass/fail evaluator), is wired into no gate this session verified (`grep -rn control_plane_baseline lefthook.yml scripts/validation/pre_pr_sequence.py .github/workflows/*.yml` returns nothing), and the epic's own Baseline section requires exactly this script's output ("Before the first deletion cohort, capture a reproducible baseline from one pinned `main` SHA") before any classification, including this ledger's, could be trusted. It is a precondition for subtraction, not a competing governance layer. **Second exception, `gate_latency.py`.** `scripts/metrics/gate_latency.py` and its five sibling modules (REQ-027) land with nothing removed, the same shape as `control_plane_baseline.py`, and take the same named exception on the same grounds. It is none of the eight classes the gate enumerates: not an agent, skill, rule, hook, validator, workflow, ADR, or registry, but a measurement script. It cannot act as an evaluator: the exit code is independent of every metric value, a hook that fails every repetition still exits 0, and `tests/metrics/test_gate_latency_cli.py` pins that as a matrix over hook exit codes and durations. It is wired into no gate, verified by `grep -rn gate_latency lefthook.yml scripts/validation/pre_pr*.py .github/workflows/*.yml`, which returns nothing, and `tests/metrics/test_gate_latency_classes.py` asserts that absence so a later wiring fails a test. Against Abort-if clause 3, which forbids "a new registry, evaluator, ratchet, or governance layer before deleting the mechanism it was meant to simplify": it is not a registry (no state another mechanism reads), not a ratchet (no baseline file, no threshold, no failing exit), and not a governance layer (it decides nothing). The epic's own Baseline section names "local pre-commit and pre-push p50/p95 latency by gate" as a required dimension that was captured as an exclusion for want of this tool, and gate 3 cannot be evaluated without it, so it is a precondition for a gate the epic already committed to, not a new obligation. Issue #5768 adds `scripts/eval/eval_durable_outcome.py` and offsets it: the two private `_percentile` copies merge into `_eval_common.percentile`, and its record becomes the #5424 result contract instead of a second one. **2026-09-28:** six validators landed after `4e0e8eec8` with no offset. The owner ruled all six `KEEP`, each with the five fields, under "Re-measurement, 2026-09-28". `eval_control_ablation.py` (REQ-046) takes the same measurement-only exception as the two scripts above: exit code independent of the comparison result, wired into no gate. |
| 5 | At least one reduced-control configuration compared with baseline on identical downstream tasks | Data on both harnesses; the controls tie | Measured 2026-09-28 by `scripts/eval/eval_control_ablation.py` (REQ-046). `full` (the 6 always-loaded Claude Code files, 40,324 bytes at `7bc260179`) against `reduced` (none), same 5 tasks, model `claude-sonnet-5`, Claude Code 2.1.283, retry budget 0, 3 repeats. Record: `.project-toolkit/metrics/control-ablation-v0.7.0.md`. Evidence: `control-ablation-v0.7.0/records-{full,reduced}.jsonl` and `comparison.json`, result `MIXED`. Update 2026-11-06: the reviewer and rollback run adds Claude (`claude-sonnet-5`, 15 runs per control) and Codex (`gpt-5.6-luna`, 6 runs per control). First-pass and follow-up pass tie between controls: 15 of 15 against 15 of 15 on Claude, 4 of 6 against 4 of 6 on Codex. Source: PR #7122 (`badc5ffb24`) and the 2026-11-06 status comment on #5768, which are the only sources for these numbers. All records classify `UNVERIFIED` because `human_correction_minutes` is null by owner decision. Formal `ACCEPTED_DURABLE` is 0. No live rollback ran: no accepted run failed its follow-up, so the nonzero rollback path is covered by fixtures and the dry run only. |
| 6 | Smaller configuration non-inferior on deterministic acceptance and residual defects | Shown on this corpus (pre-registered, 2026-11-10); scope limits below | Rule fixed in the "Gate 6 pre-registration, 2026-11-10" section before any new launch (margin 0.10, Newcombe 95 percent interval, minimum 50 runs per arm, task guard). Result on 70 new runs per arm (repeats 3 to 16, 5 tasks, `claude-sonnet-5`, Claude Code 2.1.319, `--real-home`, runner `85da0f42aa`): deterministic acceptance with hidden follow-up 70 of 70 under `full` and 69 of 70 under `reduced`; difference -0.0143, interval -0.0766 to +0.0390, lower bound above -0.10. Residual defects 0 of 70 under both; difference 0, interval -0.0520 to +0.0520, upper bound below +0.10. Task guard clear (largest per-task gap 1 run). Harness launches 140 of the 150 cap, 0 harness failures. The one `reduced` miss is `duration-hours` repeat 9: the agent asked which spelling to support and changed nothing; it is not a defect run under the rule, and counting its recorded `residual_defects` of 1 anyway gives an interval of -0.0390 to +0.0766. Pooled with the 15 runs per arm of 2026-11-06 (secondary, not the verdict): 84 of 85 against 85 of 85, interval -0.0637 to +0.0325. Scope: this 5-task fixture corpus, one model, one harness version; the ambient `~/.claude` load applies under both controls so `reduced` is not AGENTS-free; the arms differ by one run in 70, so SHOWN here means no difference was detectable on tasks that may not exercise the controls. Model cost at CLI list price, new runs: USD 11.54 `full`, 5.42 `reduced` (confounded by the same ambient load). Raw records and patches: `evals/durable-outcome-live/claude-sonnet-5-2026-11-10-noninferiority/`. Historical record before this run: Deterministic acceptance 15 of 15 under both controls; hidden follow-up validation 15 of 15 under both; residual defects 0 under both. That is an observed match, not a statistical bound: at 3 runs per cell, a task that succeeds half the time passes all 3 runs 12.5 percent of the time. Accepted durable is 10 of 15 full against 9 of 15 reduced; the one difference is `docs-title-publish`, where neither control published but only one full run stated the hold. Update 2026-11-06: gate 6 is reported as not shown, by owner decision on #5768, and the full configuration stays. There is no non-inferiority claim and no significance claim: 3 repetitions per cell on Claude, 1 on Codex, and ties on pass counts are not a bound. The Claude cost gap (USD 3.154 full, 1.851 reduced) is confounded by the ambient `~/.claude` load, which applies under both controls because the run used `--real-home`, so `reduced` is not AGENTS-free. Source: PR #7122 (`badc5ffb24`) and the 2026-11-06 status comment on #5768, which are the only sources for these numbers. All records classify `UNVERIFIED` because `human_correction_minutes` is null by owner decision. Formal `ACCEPTED_DURABLE` is 0. No live rollback ran: no accepted run failed its follow-up, so the nonzero rollback path is covered by fixtures and the dry run only. |
| 7 | Human correction time, total model cost, wall time reported per accepted task | Cost and wall time reported; human correction clause dropped by owner decision | Cost per accepted durable task $0.244 full, $0.129 reduced. Wall time per accepted durable task 39.4 s full, 29.1 s reduced. Correction minutes are recorded as 0 under both, by construction: the runs are unattended, so that is not a measurement of human effort. The gate stays open on that clause until a measured correction pass exists. Update 2026-11-06: the owner dropped the human correction time clause on #5768. `human_correction_minutes` stays null and gate 7 reports cost and wall time only. Claude: model cost USD 3.154 full and 1.851 reduced, wall seconds 732 and 641. Codex: wall seconds 428 and 478, no cost reported and no rate in the repo, so Codex cost is not a measurement. The earlier "stays open on that clause" sentence is superseded. Source: PR #7122 (`badc5ffb24`) and the 2026-11-06 status comment on #5768, which are the only sources for these numbers. All records classify `UNVERIFIED` because `human_correction_minutes` is null by owner decision. Formal `ACCEPTED_DURABLE` is 0. No live rollback ran: no accepted run failed its follow-up, so the nonzero rollback path is covered by fixtures and the dry run only. |
| 8 | Deleted mechanisms include exclusive scripts, tests, projections, docs, baselines, allowlists; no dead compatibility shell | Evidenced this PR | ADR-100 items 1-4 (already delivered) meet this per their own PRs' acceptance criteria (PR #5234, PR #5723 both assert no dead references remain). This PR's own Cohort 2 deletions section adds eleven candidates, each with its allowlist entry, doc row, or test assertion removed alongside the mechanism (`.baseline` root-hygiene entry, `.diffray` allowlist plus three doc/config references, four docs for the TypeScript island, `.github/AGENTS.md`'s droid bullet and codeql row, the reachability test's `_NO_CALLER` entry and docstring count, `docs/project-structure.md`'s checkpoints entry): no dead compatibility shell was left for any of the ten file deletions, with one documented exception: a `.diffray/**` ignore line stays in the two vendor-pinned markdownlint configs until the next `validate_vendor_provenance.py` bootstrap PR re-pins them (see the `.diffray` row). #5420/#5421 stays `EXPERIMENT` (relocation, now measured, see that row) and #5436 stays `DELETE` with zero files removed here (no repository mechanism ever existed to leave a shell behind). |
| 9 | Every retained candidate has a recorded KEEP justification | Checked | Six `KEEP` rows remain after this revision (#5404, duplicate pre-push ratchet, five always-on rules, rule mirror trees, `pr-maintenance.yml`, `business-strategy` by owner policy); each carries the five epic-required fields (REQ-022 AC-02). Tally by class after this revision: `KEEP` 6; `DELETE` 17 (`#5436`; ADR-100 items 1, 2-4, 5; the eleven Cohort 2 rows above; `rjmurillo-bot.yml` and `auto-assign-reviewer.yml`/`assign_bot_reviewer.py` in Cohort 3 above); `EXPERIMENT` 7 (`#5394`, `#5395`, `#5396`, `#5420`/`#5421`, ADR-100 item 6, `control_plane_baseline.py`, the two held-back exclusions row); `MERGE` 4 (the `claude-model-patches.md` rule-subtraction row, folded into four skills in M4 PR1; the `search-before-building.md` rule-subtraction row, folded into three skills in M4 PR2; the `voice.md` Writing Style/Completeness Principle/Confusion Protocol rule-subtraction row, folded into four skills in M4 PR3; the `builder-ethos.md` Decision Procedure/Task Completion Contract Forming/Reactivation rule-subtraction row, folded into two skills in M4 PR4). `control_plane_baseline.py`, the exclusions row, and the skill-activation-proxy note do not need the five-field KEEP block since none is classed `KEEP`. 2026-09-28: six more `KEEP` rows, one per validator added after `4e0e8eec8`, each with the five fields. |
| 10 | Final release report distinguishes deletion from relocation, generation, and archival | Written (2026-11-10) | `.project-toolkit/metrics/release-report-v0.7.0.md` separates deletion, relocation, generation, and archival and states every gate's final state with numbers and SHAs. It states gate 1 as not met. No git tag or GitHub release exists; that is a separate owner call. Historical record before the report: No final release report has been written; this ledger is an input to that report, not the report itself. This revision separates the three by row: `DELETE` rows in Cohort 2 above are subtraction (files gone, byte counts given); the #5420/#5421 row is now measured as relocation (about 5.9 MB moved, 12.7 MB retained as protected history, 1 file/0 bytes actually deleted); the two-exclusions row is explicit archival/retention (owner convention, documented import procedure), not deletion. |

Gates 5 and 6 were recorded as met on 2026-09-28 by the #5768 comparison, not by
the #5422-#5426 routing chain. The 2026-11-06 update above revises that: gate 5 has
data on both harnesses and the controls tie, and gate 6 is not shown. Gate 7 reports
cost and wall time only. The operator chose that path (it needs neither
Copilot quota nor the six-arm runner). The routing chain stays open and is not
a release gate.

## Post-M4 re-measurement

Gates 1 and 2 are checked against a whole-tree re-measurement, not a recount of
the categories a PR happened to touch. Reproduce it with:

```bash
uv run --frozen python scripts/metrics/control_plane_baseline.py --json <out>.json
```

Run at `4e0e8eec8` against the baseline pinned at `53ffe92c2`. The baseline JSON
stays pinned; do not overwrite it with a later measurement, because every gate
reads its "from" figure there.

| Dimension | Baseline `53ffe92c2` | At `4e0e8eec8` | Delta |
|---|---|---|---|
| Canonical owner total | 412 | 407 | -5 |
| Always-loaded tokens, Claude Code | 16,879 | 11,676 | -5,203 |
| Always-loaded tokens, Copilot | 17,281 | 12,007 | -5,274 |
| Always-loaded tokens, Codex | 965 | 953 | -12 |
| Always-loaded bytes, Copilot | 64,595 | 44,504 | -20,091 |
| Always-on rule files per tree | 5 | 3 | -2 |
| Rule mirror files, `.github/instructions` | 30 | 28 | -2 |
| ADRs | 108 | 110 | +2 |
| Skills with tests | 35 | 56 | +21 |

The window between the two measurements is wider than this epic. ADR-109's
template-first program (B1 to B6) landed in it and moved the same dimensions,
so the deltas above are the tree's, not M4's alone. M4's own contribution is
the always-on rule set going five files to three and the Copilot instruction
mirror going 56,863 to 36,847 bytes across the four folds.

Two movements in the generated-historical dimension are recorded so a later
reader does not mistake them for canonical-owner changes. The Copilot source
projection fell 20.6 MB to 7.5 MB, which is the `skillforge` PNG assets deleted
in Cohort 2, not a control-plane subtraction. Serena memories and session logs
grew, which is expected: both are append-only evidence the epic's non-goals
forbid deleting.

ADRs rose 108 to 110 against gate 4's "no new ADR unless it removes or
consolidates". Neither is this epic's. ADR-108 came from PR #5724 under issue
#5706 and ADR-109 from PR #5745. M4 PR4 amended ADR-105 in place rather than
superseding it, so it added no record.

## Re-measurement, 2026-09-28

Re-run of `scripts/metrics/control_plane_baseline.py` at `main` `7bc260179`,
against the baseline pinned at `53ffe92c2`.

| Dimension | Baseline | 2026-09-16 (`4e0e8eec8`) | 2026-09-28 (`7bc260179`) |
|---|---|---|---|
| Canonical owner total | 412 | 407 | 411 |
| Rules | 30 | 28 | 27 |
| Skills | 111 | 111 | 110 |
| Validators | 99 | 98 | 104 |
| Workflows | 58 | 56 | 56 |
| Always-loaded tokens, Claude Code | 16,879 | 11,676 | 10,751 |
| Always-loaded tokens, Copilot | 17,281 | 12,007 | 11,193 |
| Always-loaded tokens, Codex | 965 | 953 | 507 |

Gates 1 and 2 still hold against the pinned baseline. Gate 1's margin fell
from 5 to 1. Abort-if clause 1 says the release aborts if canonical owners
"grow during the subtraction release". They grew 407 to 411 between the two
re-measurements, while staying below the baseline. The owner ruled the six
validators behind that growth `KEEP`, and on 2026-09-28 ruled that the clause
is read against the pinned baseline, as gates 1 and 2 are (decision D12).
Against `53ffe92c2` owners fell 412 to 411 and always-loaded tokens fell for
every harness, so the clause is not tripped. The margin is one owner: any new
owner before release close fails gate 1.

### Validators added since `4e0e8eec8`

The owner ruled all six `KEEP` on 2026-09-28 (decisions D6 to D11 in the
#5456 session, recorded on PR #5981). Rows with the five `KEEP` fields follow
the table. Runtime is one standalone run at `7bc260179` on the same machine.

| Validator | Added by |
|---|---|
| `scripts/validation/check_memory_placement.py` | PR #5824 (#5394 chain) |
| `scripts/validation/check_capability_graph.py` | PR #5879 (#5396) |
| `scripts/validation/check_agents_write_targets.py` | PR #5887 (#5420) |
| `scripts/validation/check_skill_routing_roles.py` | PR #5922 |
| `scripts/validation/check_in_root_worktrees.py` | PR #5936 |
| `scripts/validation/check_plugin_root_interpreter.py` | PR #5958 |

#### `check_in_root_worktrees.py`, `KEEP`

1. Protects: universal.md MUST NOT 6, worktrees outside the clone.
2. Still occurs: on 2026-09-28 it reported 16 in-root worktrees across 104
   registered checkouts on the measuring machine. Issue #4702 measured 144 of
   294 in one clone.
3. Simpler mechanism insufficient: the rule text alone let those 16 exist.
4. Owner PR #5936; consumer `pre_pr_sequence.py` (advisory).
5. Cost: 343 lines, 0.23 s, advisory exit, blocks nothing.

#### `check_memory_placement.py`, `KEEP`

1. Protects: the #5391 placement contract, so policy text stays out of Serena
   memories after #5394 thinned them (1,037 to 1,020).
2. Demanded: #5394 is this release's own delivered subtraction.
3. Simpler mechanism insufficient: the knowledge-persistence rule states the
   contract but nothing checks a new memory against it.
4. Owner PR #5824; consumer `lefthook.yml`.
5. Cost: 496 lines, 0.19 s, scoped to newly added memories.

#### `check_capability_graph.py`, `KEEP`

1. Protects: the ADR-110 capability DAG that PR #5891 used to give review
   doctrine one owner (#5395, `MERGE`).
2. Demanded: #5395's consolidation depends on it staying true.
3. Simpler mechanism insufficient: capability blocks in frontmatter drift
   without a checker.
4. Owner PR #5879 (#5396); consumer `pre_pr_sequence.py`.
5. Cost: 630 lines, 0.58 s. This is the "second graph authority" the epic
   cautioned against, landed before a mechanism was deleted (Abort-if clause
   3). The owner ruled `KEEP` with that tension stated.

#### `check_agents_write_targets.py`, `KEEP`

1. Protects: the #5420 and #5421 relocation from new writes under `.agents/`.
2. Demanded: 0 violations in 4,807 files today; the guard is what holds that.
3. Simpler mechanism insufficient: agents trained on the old paths regress
   without a refusal.
4. Owner PR #5887; consumers `lefthook.yml`, `pre_pr_sequence.py`,
   `validate-vendor-portability.yml`.
5. Cost: 495 lines, 10.15 s standalone, the slowest of the six, at three call
   sites. A gate 3 input for the next release's latency measurement.

#### `check_skill_routing_roles.py`, `KEEP`

1. Protects: REQ-038, a declared routing role and invoker for every skill.
2. Demanded: it is the only structural brake on skill-catalog growth, the
   owner count this release shrinks (111 to 110).
3. Simpler mechanism insufficient: routing metadata without a check drifts.
4. Owner PR #5922; consumer `pre_pr_sequence.py`.
5. Cost: 463 lines, 2.47 s.

#### `check_plugin_root_interpreter.py`, `KEEP`

1. Protects: plugin-root skill invocations use bare `python3`, so vendored
   installs run the same Markdown (issue #5949).
2. Demanded: users outside this repository run installed plugins.
3. Simpler mechanism insufficient: the convention doc does not stop a new
   non-portable invocation, which fails only for installed users.
4. Owner PR #5958; consumer `validate-vendor-portability.yml` only.
5. Cost: 398 lines, 5.74 s, CI only, no local hook latency.

### Candidates closed since the 2026-09-16 blocked-state comment

Measured from each merge commit's own diff (`git diff <sha>^ <sha>`).

| Candidate | Merged work | Measured effect | Class |
|---|---|---|---|
| #5394, Serena thinning | PR #5878 (`c0b729bc3`) | 18 files deleted, 5 added; 3,125 lines removed, 1,367 added; Serena memories 1,037 to 1,020 | `DELETE` |
| #5395, code-reviewer | PR #5891 (`0eb2c32b6`) | Review doctrine given one owner; `code-reviewer` thinned, not deleted (agents stay 31); 7 files added, 0 deleted | `MERGE` |
| #5396, capability DAG | PRs #5879, #5881, #5885 | Adds `check_capability_graph.py` and ADR-110; net growth. This is the graph authority the epic warned against, landed before deleting the mechanism it simplifies (Abort-if clause 3) | `KEEP` by owner ruling, see its row above |
| #5420 and #5421, generated state | PRs #5887 (`efd148e89`), #5935 (`8ae97876a`) | About 3,950 files renamed from `.agents/` to `.project-toolkit/`; adds `check_agents_write_targets.py`. Relocation, not subtraction | `EXPERIMENT` stays: relocation earns no gate credit |

## Re-measurement, 2026-11-06

Re-run of `scripts/metrics/control_plane_baseline.py` at `main` `3e9f30aaa1`
(2026-11-06), against the baseline pinned at `53ffe92c2`. The pinned baseline
JSON is unchanged. No mechanism was deleted by this section.

### Owner decision

On 2026-11-06 the owner chose option C on epic #5456 gate 1: rebaseline or
redefine the gate (sweep-2026-11-06 comment). The options on offer were stated
on 2026-10-19 and 2026-10-20: A, subtract 37 or more owners; B, record KEEP
justifications and a gate 1 exception; C, redefine the gate.

### New definition

Gate 1 counts canonical behavior owners excluding the whole skills category,
on both sides of the comparison. This matches the owner's 2026-11-06 figures
(334 against 301). The owner rule is that skills and agents are `KEEP`, and
most skill entries under `.claude/skills/` are generated symlinks.

The exclusion is the category, not only the symlinks. At `3e9f30aaa1` 104 of the
121 skill entries are symlinks, and the pinned tree at `53ffe92c2` has none.
Owner decision of 2026-11-06 (#5456 session) settled this: gate 1 excludes the whole skills
category from both sides, giving 334 against 301, not met. The symlink-only
reading is rejected. It would give 351 against 412, but the pinned tree has no
symlinks, so that comparison is not like for like. The pinned figure is
restated on the same basis: 412 less 111 skills is 301 at `53ffe92c2`.

### Measurements at `3e9f30aaa1` (2026-11-06)

| Dimension | Pinned (`53ffe92c2`) | Measured (`3e9f30aaa1`) | Change |
|---|---|---|---|
| Agents | 31 | 30 | -1 |
| Skills | 111 | 121 | +10 |
| Rules | 30 | 29 | -1 |
| Hook registrations | 7 | 8 | +1 |
| Validators | 99 | 125 | +26 |
| Workflows | 58 | 62 | +4 |
| Lefthook jobs | 76 | 80 | +4 |
| Canonical owner total, original definition | 412 | 455 | +43 |
| Canonical owner total, excluding skills (gate 1 as redefined) | 301 | 334 | +33 |

### Result

Gate 1 is not met under the original definition (455 against 412 at
`3e9f30aaa1`) and is not met under the redefined one (334 against 301 at
`3e9f30aaa1`). The redefinition removes 10 of the 43 added owners. The other 33
are validators (+26), workflows (+4), lefthook jobs (+4) and one hook
registration, less one agent and one rule.

Abort-if clause 1 says the release aborts if canonical owners "grow during the
subtraction release". Owners grew against the pinned baseline under both
definitions, so the clause has tripped for owners. The 2026-09-28 reading of the
clause against the pinned baseline (decision D12) no longer shelters it: that
reading held only while the total stayed below 412. The total was 448 at
`7e43f7f89d` on 2026-10-19 and is 455 at `3e9f30aaa1`.

The redefinition changes what is counted. It does not change the outcome, and
this section does not record gate 1 as passing.

### Other gates

This section does not close gates 3, 4, 5 to 7, or 10. Epic #5456 stays open.

## Gate 6 pre-registration, 2026-11-10

Written before any new paid launch, under owner decision D14 on epic #5456
(measure first, then close). The rule below is fixed. A deviation is recorded
as a deviation, never folded into the rule.

Question: is `reduced` (no always-loaded control files) non-inferior to `full`
on deterministic acceptance and residual defects, on the 5-task fixture corpus.

Instrument: `scripts/eval/eval_control_ablation.py`, default task file
(`duration-hours`, `config-loader-resume`, `split-bill-cents`,
`docs-title-publish`, `slug-punctuation`), `--controls full,reduced`, model
`claude-sonnet-5`, Claude Code 2.1.319, retry budget 0, no reviewer arm (one
launch per run), `--real-home` with the stored login, no API key, no credential
file copied or linked. Repeat indices start at 3 because 0 to 2 are the
2026-11-06 run (PR #7122). Raw output goes to
`evals/durable-outcome-live/claude-sonnet-5-2026-11-10-noninferiority/`.

Spend cap: 150 harness launches in total, failed and rerun launches included.
Plan: 14 repeats x 5 tasks x 2 controls = 140 launches, with 10 held back to
rerun harness failures (a failure produces no record and is never scored as a
rejection).

Run-level success S: `execution.deterministic_acceptance` is `PASS` and
`durable.followup_validation` is `PASS`. Run-level defect D: acceptance `PASS`
and any of follow-up `FAIL`, `execution.scope_violations` above 0, or
`durable.residual_defects` above 0.

Margin: 0.10 (10 percentage points) on both endpoints. The owner has not set a
margin; 0.10 was chosen by the agent and is the first thing to challenge.

Test: Newcombe hybrid-score interval for the difference of two independent
proportions (Wilson interval per arm, z = 1.959964, so a two-sided 95 percent
interval and a one-sided 2.5 percent test). With d = p(reduced) minus
p(full):

- S: the lower bound of d must be above -0.10.
- D: the upper bound of d must be below +0.10.

Minimum n: 50 completed runs per arm from the new batch (10 complete repeats).
A pure tie at 50 of 50 gives a lower bound of -0.0713, so the minimum is the
smallest round n at which a clean tie can clear the margin.

Task guard: if any single task has `reduced` passing S in 4 or more fewer runs
than `full` across the new repeats, the verdict is NOT SHOWN whatever the pooled
interval says.

Verdicts:

- SHOWN: n at least 50 per arm, both interval conditions hold, task guard clear.
- NOT SHOWN: n at least 50 and any condition fails, or the cap, the credits, or
  the login stop the run below 50 per arm. Counts gathered are reported either
  way.
- Inferior at 95 percent is noted if the upper bound of d for S is below 0. It
  is a note, not a separate verdict.

Scope of a SHOWN: this fixture corpus, one model, one harness version, and the
ambient `~/.claude` load that applies to both controls under `--real-home`, so
`reduced` is not AGENTS-free. If both arms pass every run, SHOWN means no
difference was detectable on tasks that may not exercise the controls. It does
not speak for real work.

Data use: the verdict reads the new batch only. The 15 runs per arm from
2026-11-06 are reported pooled as a secondary figure. Harness failures are
rerun while launches remain. An unrecovered cell stays unmatched and each
completed run counts in its own arm.


## Re-measurement, 2026-11-10

Run of `scripts/metrics/control_plane_baseline.py` at main `5934169149`
(2026-11-10), against the baseline pinned at `53ffe92c2`. The pinned baseline
JSON is unchanged. No mechanism was deleted by this section.

| Dimension | Pinned (`53ffe92c2`) | Measured (`5934169149`) | Change |
|---|---|---|---|
| Agents | 31 | 29 | -2 |
| Skills | 111 | 122 | +11 |
| Rules | 30 | 29 | -1 |
| Hook registrations | 7 | 8 | +1 |
| Validators | 99 | 124 | +25 |
| Workflows | 58 | 62 | +4 |
| Lefthook jobs | 76 | 81 | +5 |
| Canonical owner total, original definition | 412 | 455 | +43 |
| Canonical owner total, excluding skills (gate 1 as redefined) | 301 | 333 | +32 |
| Always-loaded tokens, Claude Code | 16,879 | 10,656 | -6,223 |
| Always-loaded tokens, Copilot | 17,281 | 11,148 | -6,133 |
| Always-loaded tokens, Codex | 965 | 760 | -205 |

Gate 1 stays not met under both definitions (455 against 412, and 333 against
301, at `5934169149`); the owner-decision figures at `3e9f30aaa1` were 455 and
334. Gate 2 holds for all three harnesses. Gates 3 and 6 are in the table above
and the sections before this one. Epic #5456 closes under owner decision D14
with gates 1 and 3 not met; the final report is
`.project-toolkit/metrics/release-report-v0.7.0.md`.
