# Optimization Order, Review, Report, and Checks

Load this reference at the start of Phase 2 (anti-patterns), in Phases 5 and 6, before you claim a capability gain or trust a single-run flip (skill limits), or when you extend this skill. The plan file, the authoring brief, and the capability eval are in [authoring-and-gates.md](authoring-and-gates.md).

## Contents

- [context-optimizer then skillopt](#context-optimizer-then-skillopt)
- [Review](#review)
- [Bootstrap report](#bootstrap-report)
- [Skill limits](#skill-limits)
- [Anti-patterns](#anti-patterns)
- [Extension points](#extension-points)
- [Verification checklist](#verification-checklist)
- [Process flow](#process-flow)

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

Add a discovery lens in `references/discovery.md`, the plan-file lens table in `references/authoring-and-gates.md`, and `bootstrap_forms.py`. Add a hosting provider section in `references/hosted-platforms.md`. Add a grader kind in `bootstrap_eval.py`. Add a check kind in `bootstrap_drift.py`. Change the report shape in `references/review-and-report.md`.

## Verification checklist

Check each item against the run and the report draft. Route a failed item by its cause:

1. The run meets the item but the draft omits or misstates it, or the only gap is an undeleted sweep run directory: fix the draft or delete the directory. Rerun nothing. A failed blocking gate (`bootstrap_forms.py check --require-scripts`, `bootstrap_drift.py check --require`, `bootstrap_boundary.py verify`) never takes this route.
2. The run does not meet the item and rework can fix it: return to the earliest phase whose output fails the item (Phase 2 for mining and discovery, Phase 3 for selection and tool forms, Phase 4 for authored text, scripts, and claims, Phase 5 for evaluation, Phase 6 for reviews), then rerun every later phase through Phase 6. Keep the Phase 1 boundary snapshot; never rerun Phase 1 step 7.
3. Rework cannot fix the item because the run lacks something only the user or the environment can supply (for example, no agent runner exists to score the frozen cases): deliver the run as not accepted. Cost or effort is not such a reason, unless the user set a budget and the run reached it. Quote that budget and say where the run reached it. Name the item and the reason in the report's Limits row, and say there that the run is not accepted.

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
