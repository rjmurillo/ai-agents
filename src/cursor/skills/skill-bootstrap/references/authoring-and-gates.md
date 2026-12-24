# Authoring Brief, Optimization Gates, and Report

Load this reference at the start of Phase 2 (anti-patterns), in Phases 3 to 6, before you claim a capability gain or trust a single-run flip (skill limits), or when you extend this skill.

## Contents

- [Plan file](#plan-file)
- [skillforge brief](#skillforge-brief)
- [Workflow skill shape](#workflow-skill-shape)
- [Provenance contract](#provenance-contract)
- [Writing standard](#writing-standard)
- [Advanced campaigns](#advanced-campaigns)
- [Capability eval](#capability-eval)
- [Past-bug replay](#past-bug-replay)
- [context-optimizer then skillopt](#context-optimizer-then-skillopt)
- [Review](#review)
- [Bootstrap report](#bootstrap-report)
- [Skill limits](#skill-limits)
- [Anti-patterns](#anti-patterns)
- [Extension points](#extension-points)
- [Verification checklist](#verification-checklist)
- [Process flow](#process-flow)

## Plan file

Phase 3 writes one plan file outside the repository. `bootstrap_forms.py
check` validates it; Phase 4 passes each item to `skillforge`.

```json
{"project": "acme", "mode": "workflow",
 "items": [
  {"id": "I1", "skill": "acme-change-control", "lens": "change-control",
   "claim": "A change under templates/ requires a build_all.py run and a drift check",
   "evidence": ["commit 1a2b3c4 revert", "PR #812 review thread"],
   "computable": true, "form": "both", "script": "scripts/gates_for_path.py",
   "why": "Prose keeps the incident that made the rule; the script maps paths to gates"},
  {"id": "I2", "skill": "acme-architecture-contract", "lens": "architecture-contract",
   "claim": "Generators never write the install tree",
   "evidence": ["ADR-0109", "incident 2025-12-15"],
   "computable": false, "form": "scaffold",
   "why": "The rule is a design reason; its enforcement already exists as a gate the skill links"}
 ]}
```

| Field | Rule |
|---|---|
| `lens` | One of `change-control`, `debugging-playbook`, `failure-archaeology`, `architecture-contract`, `domain-reference`, `config-and-flags`, `build-and-env`, `run-and-operate`, `diagnostics-and-tooling`, `validation-and-qa`, `docs-and-writing`, `external-positioning`, `hardest-problem-campaign`, `proof-and-analysis-toolkit`, `research-frontier`, `research-methodology`, `institutional-knowledge`, or `other:<name>` |
| `evidence` | Non-empty list of source references: commit, PR thread, issue, file, decision record |
| `computable` | Required boolean on every item. `true` when a program can answer the claim from repository state; a missing or non-boolean value is a violation |
| `form` | `scaffold`, `instrument`, or `both`. `computable: true` forbids `scaffold` |
| `script` | Required for `instrument` and `both`: a path in the skill's scripts directory |
| `why` | Required for `scaffold`: why no program can carry it |
| `baseline_case` | Required in `knowledge` mode: the eval case id that shows the gap |
| `replay_eval` | Set `required`, `optional` or `not_applicable` per [replay eligibility](replay-eval.md#eligibility). Older plans can omit this field. |
| `replay_why` | Nonblank text when present. Required for `not_applicable` on the four core review lenses. Give the reason and confirmed count when relevant. |

### Sorting an item by tool form

Ask in order. Stop at the first yes.

1. Can a program answer it every time from files, git history, or a tool's
   output? It is `instrument`. If a wrong use of the answer has a history,
   or the answer has edges a reader must know, it is `both`.
2. Does it guide a judgment that depends on context a program cannot see,
   such as intent, trade-offs, or which evidence to trust? It is
   `scaffold`.
3. Is it a fact that will drift? It still needs a `reverify.json` check,
   whatever its form.

## skillforge brief

Invoke `skillforge` through its supported interface, once per selected
workflow. Pass:

1. The accepted outcome and the observations that prove it.
2. The plan items for this skill, each with its evidence label, source
   reference, and tool form.
3. The existing features to reuse, and how each output feeds the next input.
4. Constraints: output root, the `<project>-<lens>` name, the authority
   boundary, and the budget.
5. The required decision: reuse, improve, compose, or create. `skillforge`
   runs its own Phase 0 triage and may return a reuse or compose route
   instead of a new skill. Accept that route.

For review skills, isolate the author from the evaluator. Share only
`train_view.json` from replay and unrelated verified evidence. Screen
plan items and source references for held-out content before handoff.

The bootstrap skill is repository-agnostic. Each workflow it produces is
intentionally project-specific.

If `skillforge` is not installed, stop the authoring phase and report
`skillforge: UNAVAILABLE`. Do not hand-write skills to replace it.

## Workflow skill shape

Each workflow skill holds:

- **First useful action.** The command or read that starts real work.
- **Discriminating observations.** What to look at to choose a branch.
- **Decision branches.** One branch per observed outcome, each with its next
  action.
- **Outcome checks.** The observations that prove the accepted outcome.
- **Sibling routes.** Where to go for failures and out-of-scope tasks.
- **Project hints.** Only hints that prevent a known wrong turn or remove
  repeated discovery. Each surprising hint cites its source: a file, commit,
  issue, PR thread, or decision record.

Prefer a link to a maintained procedure over a copied manual. Keep `SKILL.md`
thin: triggers, outcomes, decisions, feature order, essential hints, and
sibling routes. Put conditional detail in `references/`.

**Every computable claim ships with a script.** For each `instrument` or
`both` item, the skill gets a script in its scripts directory that computes the
answer. A new script also gets tests with a positive, a negative, and an edge
case. Reuse an existing instrument first, and add a script only after you
verify the capability gap. A linked, existing instrument satisfies the script
requirement; link it instead of copying it. The tests requirement applies only
to a script you add. Prose covers what no program can carry: the reason, the
history, and where the script's answer stops being the whole answer. Reject a
draft that asks the model to count, look up, compare, or list what a script
could. Write and test each script by the `skillforge` skill's
`references/script-design-rules.md`: the shared exit codes (0 ok, 1 logic,
2 usage or configuration, 3 external, 4 auth), `main(argv)` returning the
code, and tests in the repository's test tree, never in the skill directory.
Scripts also print the examined count and stay read-only unless the skill's
outcome is a write.

The rejected alternative is "add a script only for repeated deterministic
work". It was dropped because a claim computed once is still a claim the model
can miscompute, and the repeat count is unknowable before the skill ships.
The [skill limits](#skill-limits) entry records that run `20261017T164000Z-2e1e279c` did not
show a capability gain from the script-first rule, so this rationale is a
design argument, not a measured result.

Name the map, GPS, or hybrid design (per skillforge Design Selection) only
where it changes the workflow. Use a Mermaid diagram when the branching is
easier to read as a graph. Keep each command, coordinate, authority
requirement, and success check as text beside the diagram.

## Provenance contract

Every authored skill ships `reverify.json` at its skill root, so
`bootstrap_drift.py` can detect drift before an agent follows a dead route.
Add one check per load-bearing fact: each path the skill tells an agent to
read or run, each line reference, each literal it quotes from a file, and
each retired surface it says is gone.
A `reverify.json` holds at most 200 checks; more reports the status `malformed`.
Drift stops at 900 s total, and checks it did not run report `timeout`.

```json
{"checks": [
  {"id": "R1", "kind": "path_exists", "path": "build/scripts/build_all.py"},
  {"id": "R2", "kind": "contains", "path": "AGENTS.md", "text": "ADR-042"},
  {"id": "R3", "kind": "line_count_at_least", "path": "build/scripts/build_all.py", "min": 905},
  {"id": "R4", "kind": "absent", "path": ".agents/HANDOFF.md"},
  {"id": "R5", "kind": "command", "argv": ["python3", "scripts/check.py", "--help"], "expect_exit": 0}
]}
```

Prefer `path_exists`, `contains`, `line_count_at_least`, and `absent`: they
run without executing repository code. A `command` check runs only under
`--allow-commands`. Date-stamp a volatile fact in the prose beside its check.
End each skill with a `Provenance and Maintenance` section that names
`reverify.json` and the drift command.

## Writing standard

Follow [ASD-STE100](https://www.asd-ste100.org/about_STE.html) guidance:

- Imperative instructions, active voice, short sentences.
- One action per step. One term per concept.
- Keep identifiers, paths, commands, and domain terms exact.
- Define an unfamiliar term once.
- Remove repetition and generic engineering advice the model already knows.

Call the result "STE-inspired" unless you checked it against the STE
specification and dictionary. Correct execution outranks a low word count.
Do not compress a step until it becomes cryptic.

## Advanced campaigns

Use this shape for the hardest-problem campaign, the proof and analysis
toolkit, and research lenses:

1. Number the phases. Give exact commands and the expected observation for
   each.
2. Give a failure branch for each phase.
3. Rank solution options. State what analysis or derivation each option
   needs.
4. Require an explanation that accounts for positive and negative
   observations.
5. For supported research, give three repository steps and one falsifiable
   milestone.
6. Label unproven ideas as candidates. Promote a result only through the
   project's existing change-control and acceptance gates.

## Capability eval

Capability is what an agent achieves with the skill. The eval measures it
as the pass rate with the skill minus the pass rate without it, on the same
frozen cases. Build it in every run.

1. **Write cases.** For each skill, write at least three cases outside the
   repository. If the user wants them committed, authorize their paths in
   Phase 1 (pass each to `verify` as `--also-allow`) and pass
   `--allow-in-repo` to `freeze`:
   - one from each verified correction or failure the skill targets
     (`source: correction:<ref>`), using the task the agent faced, not the
     answer it was given;
   - one from each accepted outcome (`source: outcome:<ref>`);
   - in `knowledge` mode, one per covered lens (`source: lens:<name>`).
2. **Grade deterministically.** Use `contains_all`, `regex`, or
   `json_set_f1` with gold you derived from the repository before authoring.
   A case with no deterministic gold is not a case; record it in the report's Limits row.
   When you have a realistic prompt but have not seen an answer yet, keep it
   as a draft: `expected_output` in prose, no `grader`. `bootstrap_eval.py
   check --cases FILE` validates drafts and lists the ones still waiting;
   `freeze` refuses them. Run the draft once, read the output, then write the
   grader from what you saw and what the repository says is true.
3. **Freeze** with `bootstrap_eval.py freeze` before any scored run. The
   hash makes a later edit to a case visible.
4. **Run** each case at least twice per condition (protocol advice; `score`
   does not enforce it), in fresh agent contexts
   that differ only in whether the skill is installed. Use the smaller
   model the library targets. Write one JSON line per run:
   `{"case_id", "condition": "baseline" | "with_skill", "output"}`. Add
   `duration_ms` and `total_tokens` when the runner reports them; both are
   optional, and a run without them adds nothing to the time and token means.
5. **Score** with `bootstrap_eval.py score`. Read each case status:

   | Status | Meaning | Action |
   |---|---|---|
   | `gain` | The skill raises the pass rate | Keep |
   | `no_gap` | Baseline already passes | The knowledge is not missing. In `knowledge` mode, a skill whose cases are all `no_gap` fails the gate, enforced by `score --mode knowledge` (exit 1, cases listed in `failing_cases`): drop the skill |
   | `flat` | Equal pass rates, below 1.0 | The skill does not transfer. Fix the skill or the case. `score` exits 1 when every case of a skill is `flat`, names the skill under `flat_skills`, and lists its cases in `failing_cases`. One `flat` case among other statuses does not fail |
   | `regression` | The skill lowers the pass rate | Blocking finding |
   | `incomplete` | A condition has no runs, or a run is ungraded (regex timeout) | Run it, or report it in the report's Limits row |

   Each case row also carries `signals`:

   | Signal | Meaning | Action |
   |---|---|---|
   | `never_passes` | Both conditions have graded runs and neither passes one | Suspect the grader or the prompt before the skill; read the evidence |
   | `unstable_baseline` / `unstable_with_skill` | Two or more graded runs in that condition, mixed pass and fail | Add runs before trusting the status |

   `score` also prints a `benchmark` block: for `baseline` and `with_skill`,
   the mean and sample standard deviation of pass rate (one value per
   complete case), `duration_ms`, and `total_tokens` (one value per recorded
   run), plus `delta` as `with_skill` minus `baseline`. A metric nobody
   recorded reports `n` 0 and a null delta, never zero. `score --detail`
   adds `runs`: one record per run with its pass flag, a one-line evidence
   string (terms found and missing, whether a pattern matched, or the F1 with
   missing and extra items), and the recorded time and tokens. Read the
   evidence before you trust a pass; a pass with thin evidence is a grader to
   tighten, and a grader that passes in both conditions is a case to drop.
6. **Read the capability transcript before you edit.** For a `flat` or `regression`
   case, read the execution transcript of its runs, not only the evidence
   string. Look for the instruction that caused wasted steps, or the
   guidance the agent lacked. Then edit the skill and score again. Source:
   <https://agentskills.io/skill-creation/evaluating-skills> (iterating).

When no agent runner is available, freeze the cases anyway and report
`capability: NOT RUN (no runner)` with the frozen file. The next run scores
them.

## Past-bug replay

After the ordinary capability comparison, run [past-bug replay](replay-eval.md)
for eligible skills. The evaluator keeps held-out prompts, transcripts and
grades private. Give authors training feedback only. A required replay
must show `generalized` before optimization. Block regressions even on an
advisory run. Cheaper output that loses quality fails.

## context-optimizer then skillopt

The order is fixed. Each stage reads the previous stage's output.

1. **context-optimizer.** Run it on each authored skill and its composition.
   - Inspect duplication, placement, retrieval cost, and the first useful
     action.
   - Delete redundant content before compressing.
   - Keep trigger-critical decisions and essential hints in `SKILL.md`.
   - Preserve scope, commands, prerequisites, branches, authority, and
     acceptance conditions.
   - Check that every reference link resolves after a move.
   - Add no always-on context. Change no instruction outside the boundary.
2. **skillopt.** Run it only when all preconditions hold. Otherwise
   report `skillopt: NOT RUN` and name the missing precondition.
   - context-optimizer completed on this skill.
   - The capability eval froze this skill's cases. They are the held-out
     set; never tune on them and then report them as held out.
   - Any required replay passed for the incumbent. Before accepting a
     changed candidate, rerun the required replay on that exact candidate
     and frozen split. Verify its prompt digests and verdict. Use only those
     results for `export-skillopt`. Majority votes cannot override a failure.

   Follow the `skillopt` acceptance gate as well as these constraints.
   - The context-optimized draft is the incumbent.
   - Freeze the evaluation cases before any candidate exists. Verified
     session failures may select tasks. They never become fabricated gold
     answers.

   Reporting rule: an accepted candidate is not installed. Report it as
   accepted but not deployed until the canonical source and its mirrors
   carry it.
3. **Description trigger check.** The capability eval installs the skill
   for every `with_skill` run, so it never tests whether the description
   makes the agent load the skill. For each authored skill, run `skillopt`'s
   `references/description-optimization.md`: trigger queries with near-miss
   negatives, three runs per query, and a fixed train and validation split.
   Otherwise report `description-trigger: NOT RUN` with the reason. Source:
   <https://agentskills.io/skill-creation/optimizing-descriptions>.

## Review

1. Run three independent reviews on the final workflows. Independent means
   a separate agent context that receives only the artifacts and the
   requirements, never the author's reasoning.
   - Factual: run `bootstrap_mine.py claims` and `bootstrap_drift.py check --require`
     (without `--allow-commands` unless the user approved the argv list) first, then check what the scripts cannot: provider semantics, and
     whether each claim is true, not only whether its path exists.
   - Doctrine: the repository's instruction files, rules, and authority
     limits.
   - Usability: a zero-context engineer or a smaller model reaches the
     outcome from the skill alone. The capability eval is the measured
     form of this review. Inspect the replay verdict and diagnostics too,
     including the train and held-out deltas, near misses and warnings.
   - Tool form: every computable claim is backed by a script, and no
     script hides a judgment that needs prose.
2. Follow `skillforge`'s own review requirements.
3. Check that every referenced sibling skill and script exists in the
   supported installation.
4. Judge the composition by outcome, not by the number of features invoked.
5. Fix blocking and important findings by returning to Phase 4. Run
   context-optimizer, capability, replay and eligible skillopt gates
   again on changed workflows. Replace any exposed held-out cases.
6. Never write an approval marker yourself in place of an independent review.
7. Offer a human review. The user may read each case's `with_skill` and
   `baseline` outputs and record feedback per case, as
   `{"<case_id>": "<specific complaint>"}`, where an empty string means the
   output was fine. Feedback shapes the next Phase 4 edit. It never replaces
   an independent review or the capability gate. Source:
   <https://agentskills.io/skill-creation/evaluating-skills> (human review).

## Bootstrap report

Return these sections. Use `UNAVAILABLE`, `NOT RUN`, or `UNMEASURED` instead
of a guess.

| Section | Content |
| --- | --- |
| Mode | `workflow` or `knowledge`, and the gate evidence per skill |
| Workflows | Name, accepted outcome, state: authored (files written), evaluated (capability eval scored), or installed (a fresh harness session lists it) |
| Tool forms | Per skill: counts of scaffold, instrument, and both items; scripts shipped; `bootstrap_forms.py` exit code |
| Capability | Per skill: baseline and with-skill pass rates, capability delta, case statuses, model, runs per condition; else `NOT RUN` with the frozen cases path |
| Past-bug replay | Decision and reason, confirmed count, split sizes and hashes, model, trials, train and held-out catch rates and deltas against baseline and any incumbent, noise floor, overfit gap, warnings, verdict, cost or `NOT RUN` with reason |
| Description trigger | Per skill: validation trigger pass rate and fresh-query pass rate from the description check; else `description-trigger: NOT RUN` with the reason |
| Provenance | Per skill: `reverify.json` check count; `bootstrap_drift.py` and `claims` exit codes |
| Reused features | Existing skills and scripts each workflow composes |
| Verified shortcuts | Each hint with its evidence label and source reference |
| Source coverage | Repository, discourse, each session client, memory, and one row per sweep source class: read, partial, declined, not connected, or `UNAVAILABLE`, with items read and what was not read |
| Friction map | The sweep's `friction-map.md` table by system, `pattern_counts`, incidents used and dropped, `single_reader` and `incomplete` counts; else `NOT RUN` with the reason |
| Knowledge gaps | Each `knowledge_gaps` row: incident key, disposition, and the skill, document finding, or owner question it became |
| Stages | skill-doctor, candidates, skillforge, context-optimizer, capability eval, past-bug replay, skillopt, description trigger check, review, human review: ran, reused, or skipped, with the reason |
| Evaluation | Accepted results, human corrections, rejected attempts, recovery, unnecessary discovery; tokens, tool calls, context size, elapsed time where measured, else `UNMEASURED` |
| Boundary | Output root, authorized names, `bootstrap_boundary.py verify` exit code |
| Limits | Unresolved disagreements, unmeasured outcomes, smaller-model checks not run; each failed checklist item with its reason, or verification `NOT RUN`; and `not accepted` if any remains |
| Handoff | Uncommitted files and the commands the user runs next, such as the repository's build and validation gates |

## Skill limits

- The instrument-first rule has not yet shown a capability gain. Run `20261017T164000Z-2e1e279c` found no F1 gain on T1 to T4 (T1 0.867 to 0.872; T2 to T4 stayed at 1.000) at 1.4x to 2.5x cost per run (the report is at `evals/skill-bootstrap-capability/reports/20261017T164000Z-2e1e279c/REPORT.md` in the rjmurillo/ai-agents repository, not in this skill). Untested hypotheses: reproducibility across runs, and repositories where ad hoc scripts are hard to write.
- `bootstrap_forms.py check --require-scripts` stays a blocking gate (owner decision D18, 2026-10-24). It loosens only when a named consumer needs it.
- Per-case `gain` and `regression` have no noise floor. Run each case at least twice and treat a single-run flip with suspicion.

## Anti-patterns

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

## Extension points

Add a discovery lens in `references/discovery.md`, the plan-file lens table in `references/authoring-and-gates.md`, and `bootstrap_forms.py`. Add a hosting provider section in `references/hosted-platforms.md`. Add a grader kind in `bootstrap_eval.py`. Add a check kind in `bootstrap_drift.py`. Change the report shape in `references/authoring-and-gates.md`.

## Verification checklist

Check each item against the run and the report draft. Route a failed item by its cause:

1. The run meets the item but the draft omits or misstates it, or the only gap is an undeleted sweep run directory: fix the draft or delete the directory. Rerun nothing. A failed blocking gate (`bootstrap_forms.py check --require-scripts`, `bootstrap_drift.py check --require`, `bootstrap_boundary.py verify`) never takes this route.
2. The run does not meet the item and rework can fix it: return to the earliest phase whose output fails the item (Phase 2 for mining and discovery, Phase 3 for selection and tool forms, Phase 4 for authored text, scripts, and claims, Phase 5 for evaluation, Phase 6 for reviews), then rerun every later phase through Phase 6. Keep the Phase 1 boundary snapshot; never rerun Phase 1 step 7.
3. Rework cannot fix the item because the run lacks something only the user or the environment can supply (for example, no agent runner exists to score the frozen cases): deliver the run as not accepted. Cost or effort is not such a reason. Name the item and the reason in the report's Limits row, and say there that the run is not accepted.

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

## Process flow

```mermaid
flowchart TD
    A[1. Scope, mode, outcomes, boundary snapshot] --> B[2. Diagnose existing skills, mine, discover]
    B --> C[3. Select skills and sort each item by tool form]
    C --> D[4. skillforge authors scripts and prose, claims check]
    D --> E[5. context-optimizer, capability eval, then skillopt]
    E --> I[6. Independent review]
    I --> K{Blocking or important findings?}
    K -->|Yes| D
    K -->|No| J[Verify boundary, route failed checklist items, deliver]
```
