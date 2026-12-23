---
name: skill-bootstrap
version: 1.0.0
description: "Mine repo history into evaluated skills. Do NOT use for usage diagnosis (use skill-doctor)."
license: Apache-2.0
user-invocable: true
metadata:
  domains: [skill-creation, onboarding, workflow, knowledge-handoff]
  capability:
    kind: orchestrator
    owns:
      - project-workflow-skill-bootstrap
    depends-on: []
    status: active
  inputs:
    target-repository:
      source: user
    output-root:
      source: user
    bootstrap-mode:
      source: user
    accepted-outcomes:
      source: user
    bootstrap-budget:
      source: user
  outputs:
    project-skills:
    project-skill-scripts:
    capability-eval:
    bootstrap-report:
  routing:
    role: front-door
    invoker: autoplan
    trigger: autoplan's long-tail resolver matches a request to build a project's workflow skill library
    user-facing: true
    intents:
      - bootstrap skills
      - capture project workflow knowledge
      - build this repo's skill library
      - project skill library
      - audit agent reply friction
---

# Skill Bootstrap

> Build tools that build capability. Compute what can be computed; write
> prose only for what cannot. Measure each skill against a no-skill
> baseline. Report what you did not measure.

A bootstrap run turns a project's unwritten knowledge into skills an agent
depends on. Each piece of knowledge takes one of two **tool forms**:

| Form | Analogy | Ships as | Use for |
|---|---|---|---|
| **scaffold** | a map | prose the model reasons with | rationale, invariants, failure history, evidence bar, judgment calls |
| **instrument** | a GPS | a deterministic script in the skill's scripts directory | anything computable from repository state: gate lookups, path checks, counts, rankings |
| **both** | map plus GPS | script plus the prose that says why and where its answer stops | most load-bearing knowledge |

The goal is **capability**: what an agent achieves *with* the skill. It is
not competence without the tool. So every computable claim ships as a
script, and every skill gets a score with and without it. Installing this
skill does nothing; only an explicit request starts a run.

## Triggers

- `bootstrap skills`
- `capture project workflow knowledge`
- `build this repo's skill library`
- `project skill library`
- `audit agent reply friction`

## When Not To Use

| Request | Route |
|---|---|
| Create or improve one skill | `skillforge` |
| Save a workflow you just finished as a skill | `skillify` |
| Improve a skill against a scored eval set | `skillopt` |
| Decide placement or compress a skill without an eval | `context-optimizer` |
| Scaffold README or architecture templates | `technical-writing` (procedure: `references/codebase-documenter.md`) |
| Refresh an existing library | This skill: run [drift](#maintenance-drift-loop) and Phase 2 diagnosis; pass verified improvements as `--update` |

## Prerequisites

`skillforge` (Phase 4) and `context-optimizer` (Phase 5) are required.
`skill-doctor` diagnoses existing skills (Phase 2). `skillopt` tunes scored
skills (Phase 5); its `mine_sessions.py` also probes session sources.
Record each missing one as `UNAVAILABLE` in the report.

## Process

```mermaid
flowchart TD
    A[1. Scope, mode, outcomes, boundary snapshot] --> B[2. Diagnose existing skills, mine, discover]
    B --> C[3. Select skills and sort each item by tool form]
    C --> D[4. skillforge authors scripts and prose, claims check]
    D --> E[5. context-optimizer, capability eval, then skillopt]
    E --> I[6. Independent review]
    I --> K{Blocking or important findings?}
    K -->|Yes| D
    K -->|No| J[Verify boundary and deliver]
```

In the commands below, `<output-root>` is `.claude/skills` or `.github/skills`. Pass `--name` once per skill. Add an optional flag inside a command, before its `; fi`; words after the closing `)` run as a separate command. On Windows
PowerShell, see [references/scripts.md](references/scripts.md#windows-powershell).

### Phase 1: Scope, mode, outcomes, boundary

1. **First action:** run `git rev-parse --show-toplevel` and `git rev-parse HEAD`. List the skills under `.claude/skills/` and `.github/skills/`.
2. Find the audience and harnesses from the instruction files present, such as `AGENTS.md`, `CLAUDE.md`, and `.github/copilot-instructions.md`.
3. Select one `<output-root>`. If the repository generates skills from another source, such as a template directory, stop. Ask the user to choose one:
   - authorize the canonical paths, which you then pass to `verify` as `--also-allow <path>`; or
   - receive proposals only, with no skill files written.
4. Choose the **mode**:

   | Mode | Gate for a skill | Use when |
   |---|---|---|
   | `workflow` (default) | Verified friction: corrections, reverts, long review rounds, review failures, missed items, corroborated sweep incidents | People or agents lose time on known routes |
   | `knowledge` | A lens has verified content AND a frozen baseline case shows a model without the skill gets it wrong | Knowledge handoff: domain theory, architecture rationale, research method, with no friction record yet |

   Neither mode has a quota. A lens with no gate evidence gets no skill.
5. Choose 1 to 3 accepted outcomes (workflow) or the lenses to cover (knowledge). Ask the user first. If the user has none, take them from the Phase 2 `candidates` ranking. For each, write the observations that prove it meets project standards. A green check or a merged change is an intermediate result, not proof.
6. Respect explicit budgets. Ask at most five questions in total, and only for facts that evidence cannot supply. One may confirm sweep scope and consent for private channels and mailboxes.
7. Record the boundary before any write. Put the snapshot in the system temp directory or a session scratch directory, and keep the same path for Phase 6:

   ```bash
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_boundary.py snapshot --repo . --output-root <output-root> --out "<snapshot path>"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ```

**Authority.** Write only under `<output-root>` or paths authorized in step 3. Optional ADR backfill allows only new, individually approved drafts in an existing ADR folder the user explicitly authorizes. Outside the repo allow only the snapshot, plan, doctor artifacts, new sweep directory (delete at run end), miner output, opt-in ADR scan reports, eval and replay files (including temporary historical snapshots). Never mutate the target repository's git state, deploy, publish, send messages or change trackers or platform settings. Use read tools only on connected servers. Update only in-boundary skills named by `--update`. Otherwise compose or propose.

### Phase 2: Mine candidates, then discover

1. Invoke `skill-doctor` once to diagnose the existing project skills.
   Reuse matching artifacts when doctor supplied this run's initial seed.
   Follow the [existing-skill improvement loop](references/discovery.md#existing-skill-improvement-loop)
   for scope, artifact reuse, unavailable evidence, and recursion prevention.
   Pass its inventory through `--sessions-json`; treat proposed edits as
   candidates for Phase 3, not permission to apply them.

2. Mine before browsing. Exclude generated mirrors. When `reverts_truncated` is true, raise `--max-commits` (default 3000).

   ```bash
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_mine.py candidates --repo . --top 10 --exclude <generated-prefix>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ```

   For pre-merge defect checks, follow [past-bug replay](references/replay-eval.md) now. Set `OUT` to a private directory outside the repo. Mine, independently vet and freeze before discovery. Give discovery only `train_view.json` from replay. Keep held-out cases sealed even when screening other evidence.

   ```bash
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_replay.py mine --repo . --out "$OUT/candidates.json"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ```

   For `bootstrap_mine.py candidates`, optionally add `--sessions-json <inventory.json>` for deterministic
   skill-doctor repeated-tool/error counts, or repeat `--hosted-json <export.json>`
   for offline GitHub PR/issue and Azure DevOps PR/work-item observations.
   Follow the [offline friction-input reference](references/discovery.md#offline-friction-input-reference).
   Review fields in `--prs-json` add `review_failures` (a rule or file area on 3 or more pull requests in 90 days, or a disposition category on 3 `--dispositions-json` entries) and `missed_items` (fixes naming their introducer). One cluster or missed item, once read, satisfies the workflow gate. The script proves a marker recurred, not a shared cause. [Method](references/discovery.md#review-friction-repeated-failures-and-missed-items); arXiv:2610.32313, CRBugBench.
   Imports are `candidate_unverified`, not verified friction. Do not import
   qualitative report grades or bypass verification, authoring or evaluation.
   Judged sweep incidents enter only through `--sweep-json`, as keys and counts.

3. Sweep friction beyond the repository: inventory every connected server,
   resource, prompt, and skill (no fixed list), gather sanitized evidence to
   files, run each judge rubric twice in independent agents, and tally with
   `bootstrap_sweep.py`. Cover human, agent, tool, and process friction;
   institutional knowledge gaps first. Follow
   [references/friction-sources.md](references/friction-sources.md).

4. Follow [references/discovery.md](references/discovery.md) from the mined cases: repository and discourse, the 17 discovery lenses, workflow gaps, and session and memory sources. When an outcome touches PRs, pipelines, trackers, or releases, also follow [references/hosted-platforms.md](references/hosted-platforms.md). Finish discovery before any authoring. In `knowledge` mode, freeze the baseline cases with `bootstrap_eval.py freeze` before the baseline run, so the hash covers them before any result exists. Cases carry skill names, so check each name with `bootstrap_boundary.py plan` before the freeze; see [Knowledge mode](references/discovery.md#knowledge-mode) for what a later rename costs.

5. ADR backfill is **off by default**. With no explicit opt-in, skip every `bootstrap_adr.py` call and write no ADRs. When the user opts in, follow [ADR backfill](references/adr-backfill.md). Proposals show source evidence and leave the repository untouched. Write a Proposed ADR only for each explicitly accepted ID and only in the explicitly authorized ADR folder.

### Phase 3: Select skills and sort by tool form

Propose a decision per outcome or lens. Record `replay_eval` per item. `skillforge` makes the final call.

| Evidence | Decision | Output |
|---|---|---|
| An existing skill reaches the outcome and no verified gap remains | Reuse | Report row only |
| Verified gap sits inside a skill within the boundary | Improve | `--update <skill>` |
| Two or more skills cover the outcome, but state is lost between them | Compose | One thin `<project>-<lens>` skill that sequences them |
| No skill covers the outcome and the mode's gate holds | Create | One `<project>-<lens>` skill |

Then sort every verified item by tool form and write the plan file (schema in [references/authoring-and-gates.md](references/authoring-and-gates.md#plan-file)). Ask one question per item: **can a program compute this from repository state?** If yes, it is `instrument` or `both`, never scaffold-only. Validate the plan, then names and conflicts:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_forms.py check --plan "<plan path>"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_boundary.py plan --repo . --output-root <output-root> --project <project> --name <project>-<lens>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

To improve an existing skill, pass it twice: `--name <skill> --update <skill>`. Exit code 1 from either command means a violation, a conflict, or an invalid name: fix the plan, rename, get authorization for `--update`, or drop the skill. Never overwrite blindly.

### Phase 4: Author through skillforge

Share only `train_view.json` from replay. Invoke `skillforge` once per selected skill with the brief in [references/authoring-and-gates.md](references/authoring-and-gates.md). Every `instrument` or `both` item ships its script and tests; every skill ships `reverify.json`. Run independent skills in parallel agents when the harness supports it. If `skillforge` is unavailable, report `skillforge: UNAVAILABLE` and stop authoring. After authoring, prove the scripts exist and the text is grounded:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_forms.py check --plan "<plan path>" --skills-root <output-root> --require-scripts; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_mine.py claims --repo . --authored <output-root>/<new-skill> <output-root>/<new-skill>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

Pass each skill this run wrote or updated with `--authored`, so its uncommitted files count. A `claims` finding with context `current` is a defect to fix. A `historical` one is a hint: read the line and decide.

### Phase 5: context-optimizer, capability eval, then skillopt

1. Run `context-optimizer` on each authored skill and its composition. If it is unavailable, report `context-optimizer: UNAVAILABLE` and `skillopt: NOT RUN`.
2. Run the [capability eval](references/authoring-and-gates.md#capability-eval). Freeze before the first run and reuse the knowledge-mode freeze. Compare `baseline` (no skill) and `with_skill` on each case.

   ```bash
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_eval.py freeze --cases "<cases path>" --out "<frozen path>"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_eval.py score --frozen "<frozen path>" --results "<results path>"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ```

   A `regression` or `incomplete` case blocks acceptance. Regex timeouts leave cases `incomplete`. If every case for a skill is `flat`, `score` exits 1 in both modes, names the skill under `flat_skills` and lists its cases in `failing_cases`. Fix the skill or cases. One `flat` among other statuses does not fail. Drop or justify a skill whose cases are all `no_gap`. In knowledge mode pass `--mode knowledge` to `score` so all `no_gap` also fails.

   For eligible skills [replay historical bugs](references/replay-eval.md). Run `bootstrap_replay.py validate` and `build-prompts` with `--context worktree_at_introducer`, then use an external reviewer and `score --aggregate`. Require held-out gain without quality loss for model reviews with 20 or more confirmed pairs. With 6 to 19 pairs, `--aggregate` exits 1 as `inconclusive`. Run plain `score` for per-case results. That sample is advisory.
3. Run `skillopt` only after steps 1 and 2, with frozen held-out cases. Otherwise report `skillopt: NOT RUN` and why.

### Phase 6: Review, verify, and deliver

1. Run the three independent reviews in [references/authoring-and-gates.md](references/authoring-and-gates.md#review). Self-authored approval is not review evidence.
2. Send blocking and important fixes back through Phase 4 and Phase 5.
3. Prove provenance holds, then prove the boundary held, with the same snapshot path:

   ```bash
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_drift.py check --repo . --skills-root <output-root> --name <new-skill> --require; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_boundary.py verify --repo . --snapshot "<snapshot path>" --output-root <output-root> --name <new-skill>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
   ```

   Run the drift check without `--allow-commands` unless the user approved the argv list of each `command` check; a skill whose checks were all skipped reports `skipped`, which proves nothing, so `--require` fails it.

   Add `--update <skill>` for each authorized improvement and `--also-allow <path>` for each path the user authorized in Phase 1. A file grant covers that exact path; end a directory grant with `/`.
   For ADR backfill, add `--also-create <repo-relative file>` for each draft actually created. Use the original snapshot and keep drafts untracked until verify exits 0. See [ADR backfill](references/adr-backfill.md#verify-the-boundary) for the command and draft delivery checks.
4. Deliver the report defined in [references/authoring-and-gates.md](references/authoring-and-gates.md#bootstrap-report).

## Reply-friction audit

`audit agent reply friction` measures where agent replies cost the reader effort: buried decisions, unexplained identifiers, needless offers, and pushes to continue. It ends in a local report, authors no skill, and can run alone. Follow [references/reply-friction.md](references/reply-friction.md); `replies_audit.py` does the counting. Rationale: it mines the same session evidence as Phase 2, and each confirmed pattern is a Phase 3 candidate.

## Maintenance: drift loop

Skills decay as the repository moves. Run the drift check on a schedule, after a large merge, or before relying on a library you did not author:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_drift.py check --repo . --skills-root <output-root>; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

Exit code 1 lists `update_candidates` and gives `update_args` as a JSON list of argv tokens. Pass those tokens as separate arguments to a new bootstrap run; never paste them into a shell string. A skill directory whose name is not kebab-case is reported `malformed` and is left out of `update_args`. A skill whose checks hit a timeout (a slow command, or the 900 s total deadline) and none failed is `incomplete`: it exits 1 and is listed under `timed_out`, not in `update_candidates`. Re-run the check for it; do not rebuild it. For a library authored before `reverify.json` existed, run `bootstrap_mine.py claims` on it instead.

## Scripts

Standard-library CLIs print JSON. `bootstrap_adr.py draft` creates a new ADR in write mode. `bootstrap_eval.py freeze` writes inside the repository only with `--allow-in-repo`. Exit code 0 means success and exit code 1 means findings. See [scripts](references/scripts.md) for other codes, writes and PowerShell. Miner modules include `bootstrap_friction.py`, `bootstrap_review.py` and `review_clusters.py`. Replay uses `replay_mine.py`, `replay_split.py`, `replay_snapshot.py`, `replay_score.py` and `replay_aggregate.py`.

`bootstrap_drift.py` runs a `command` check only with `--allow-commands`, which executes repository code. Never pass it in a job that holds secrets or runs on untrusted pull request content.

## Limits

- The instrument-first rule has not yet shown a capability gain. Run `20261017T164000Z-2e1e279c` found no F1 gain on T1 to T4 (T1 0.867 to 0.872; T2 to T4 stayed at 1.000) at 1.4x to 2.5x cost per run (the report is at `evals/skill-bootstrap-capability/reports/20261017T164000Z-2e1e279c/REPORT.md` in the rjmurillo/ai-agents repository, not in this skill). Untested hypotheses: reproducibility across runs, and repositories where ad hoc scripts are hard to write.
- `bootstrap_forms.py check --require-scripts` stays a blocking gate (owner decision D18, 2026-10-24). It loosens only when a named consumer needs it.
- Per-case `gain` and `regression` have no noise floor. Run each case at least twice and treat a single-run flip with suspicion.

## Anti-Patterns

| Avoid | Instead |
|---|---|
| One skill per lens to fill a quota | Author only where the mode's gate holds |
| Prose that asks the model to compute an answer | Ship the script; keep prose for why and for where the script's answer stops |
| Reporting capability `UNMEASURED` by default | Freeze cases and score with and without the skill |
| A skill with no `reverify.json` | Machine-checkable provenance, so drift is detected, not discovered |
| Copying a maintained procedure into a skill | Link to it; add only the hint that prevents a known wrong turn |
| A friction ledger, registry, or per-fact database kept in the repository | Put the lesson in the skill with a source reference; sweep and audit run directories are temporary |
| Writing generated skill copies when the repo renders from templates | Stop at Phase 1 step 3 and ask |
| Reporting a stage that never ran | Report `UNAVAILABLE` or `NOT RUN` with the reason |

## Extension Points

Add a discovery lens in `references/discovery.md`, the plan-file lens table in `references/authoring-and-gates.md`, and `bootstrap_forms.py`. Add a hosting provider section in `references/hosted-platforms.md`. Add a grader kind in `bootstrap_eval.py`. Add a check kind in `bootstrap_drift.py`. Change the report shape in `references/authoring-and-gates.md`.

## Verification

- [ ] Every selected skill names its mode gate evidence and the observations that prove its outcome.
- [ ] `bootstrap_mine.py candidates` ran before discovery, or the report says why not.
- [ ] `bootstrap_sweep.py tally` exited 0 with a coverage row per source class, or the report says why not; the run directory was deleted.
- [ ] `bootstrap_forms.py check` exited 0 on the final plan with `--require-scripts`: no computable item is scaffold-only.
- [ ] `bootstrap_mine.py claims` reports no `current` finding in authored skills.
- [ ] `bootstrap_eval.py score` ran on frozen cases; the report gives each skill's capability delta, and no case is `regression` or `incomplete`, and no skill has every case `flat`.
- [ ] The report records each replay decision, train and held-out results or why replay did not run.
- [ ] `context-optimizer` ran before `skillopt`, or the report names the skipped stage.
- [ ] Independent factual, doctrine, and usability reviews ran on the final text.
- [ ] `bootstrap_drift.py check --require` and `bootstrap_boundary.py verify` exited 0. The verify examined count is above zero unless the run wrote only proposals.
- [ ] The report separates authored, evaluated, and installed states, and lists unmeasured results.
