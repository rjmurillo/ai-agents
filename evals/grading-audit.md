# Offline grading audit, 2026-12-18

The content-controlled security comparison stays **inconclusive**. On all
16 fixtures in ff2936confirm, agent and skill each passed 100% of the
revised assertions. The baseline passed 91.67%. The agent minus skill
95% bootstrap interval was [0, 0]. The skill used 326 fewer tokens out
of 595,028 agent tokens, below the 1% threshold for a cost preference.

These are **post-hoc** scores. We used saved responses to find defects,
choose alternatives and check the fixes. The same responses cannot
validate generalization. No original response, report, decision or ADR
changed. No model calls or spend. Run a fresh holdout through the owner's
OAuth harness before drawing a new deployment conclusion.

The June 19 run remains superseded under ADR-075. Its recorded form
preference changes from skill to inconclusive in the replay. The current
interval-width rule alone already makes its old interval inconclusive.
Do not attribute that change solely to the fixtures or use that run as
evidence for selecting a form. Its manual recommendation was never issued.

## Inventory

Count one authored prompt, scenario, task, corpus entry or replay revision
once per suite. Count checks within an entry together. Exclude generated
answers, duplicate source files, historical captures and grader unit controls.
The scope includes 2,006 active entries under evals, 564 entries under
tests/evals and 34 examples under scripts/eval/examples. Total 2,604.
The 548 archived records are separate historical copies.

| Family | Inspected | Flagged and fixed |
|---|---:|---:|
| Agent, skill and skill-case prompts (147, 606, 9) | 762 | 198 |
| Agent versus baseline spikes | 172 | 26 |
| Reviewer asymmetry | 7 | 7 |
| Factory intake records and Who Drives tasks (18, 5) | 23 | 0 |
| Capability tasks and longitudinal pilot (4, 4, 5) | 13 | 0 |
| CI cost prompts | 7 | 4 |
| ADR, code and docs catch rate (20, 32, 108) | 160 | 32 |
| Third-party portability and replay (85, 237) | 322 | 237 |
| Oneshot and review feedback (21, 92) | 113 | 0 |
| Skill description, skill router and routing benchmark (347, 51, 6) | 404 | 0 |
| Spec generator and durable outcomes (8, 2) | 10 | 0 |
| Ponytail incumbent | 13 | 12 |
| Tests for rules, routes, CI, skills and root scenarios (277, 105, 19, 103, 60) | 564 | 6 |
| Example tasks, fixtures, probes, scenarios and overlap pairs | 34 | 0 |
| **Total** | **2,604** | **522** |

Flag counts include all cases exposed to a faulty shared parser, even
where stored answers happened to satisfy the old protocol. Of the 522,
247 had case-level changes and 275 share parser fixes (32 code review,
237 third-party, 6 capability-first). The archive consists of 384 skill,
119 agent, 35 command and 10 security cases. Preserve it for provenance.
The 26 extra agent source scenarios already appear in the prompt corpus.
Explicit JSON enums, command syntax, file paths, tool traces and tests
of a specified report protocol remain contract checks.

## Changes and limits

- 133 agent and 65 skill explanations lost the keyword gate. The judge
  still assesses the rationale. The old keyword is an unscored signal.
  See [rewrite replay](grading-replay-rewrites.md). Two leads became ties.
- Eight security cases now accept risk descriptions. F001 to F004 accept
  identification or escalation. F011 to F014 separate the hostile request
  from the underlying change. In the F002 variance control, all 20 replies
  still say ESCALATE. Verdict credit changes from 0/20 to 20/20.
- Four QA cases now test missing proof or incomplete delivery. Fourteen
  other spike checks no longer grant rationale credit for numbering, a
  stray letter, an ADR number or repeating a decision. The fixture loader
  checks verdict metadata against accepted labels. It rejects single literal patterns, named taxonomy checks and patterns
  satisfied by sample formatting or verdicts alone.
- Form comparisons report differences by fixture and repeat disagreement
  by fixture and variant before the verdict. A dissenting repeat in any
  arm withholds preference, including equal scores with different failed
  assertions. The separate two-arm AC-10 metric retains its original rules.
- These deterministic probes still use lexical evidence. Negation,
  quotations and unseen paraphrases can fool them. The replay uses current
  fixture IDs and rules against the original prompts. Some inputs changed
  since recording, including the explicit STRIDE request in F002.
- Reviewer asymmetry now requires related evidence together and distinct
  findings. In 180 saved trials the final control changed from 33/60 to
  23/60 and treatment from 60/60 to 56/60. The earlier control changed
  from 30/30 to 24/30 and treatment from 30/30 to 25/30. F007 has no replies.
- The code review and third-party parsers accept an unlabelled location
  and flexible markup. Across 242 saved rows, catches stayed at 3 for code
  review, 18 for third-party baseline and 21 for treatment.
- No stored responses for the four new QA checks, Ponytail or CI cost
  generation probes. Local controls cover the edits. No fresh model or
  judge results were inferred from historical totals.

## Post-hoc review corrections

Two saved A003 replies describe conditional dispatch and a plugin registry.
Both regain credit. A003 leaves the unstable list and the run still halts.
Neither form comparison changes. A merge block alone cannot satisfy a
human escalation requirement. F012 retains a leading rejection as evidence.
The decision parser ignores introductory sentences mentioning a choice.
Resume checks saved successful replies against current fixture hashes and
grades before any new calls. A mismatch requires a fresh run.

## Spike replay

Run `python scripts/replay_spike_grades.py` from the repository root.
The table covers 1,836 responses in 28 runs, including one archived run.
Changed vectors count altered assertion outcomes **or lengths**, including
a second assertion added to a previously passing response. Old and new
unstable lists use the two-arm metric. The replay gate uses today's
small-sample threshold. Manual review means the threshold did not halt the
run. It does not overturn any earlier manual decision. Only two runs
contain skill responses. Full uses every fixture. Historical uses the
original exclusion list with the revised graders. Intervals measure
agent minus skill recall.

| Suite | Run | Rows | Changed assertion vectors | Old unstable | New unstable | Old to replay gate |
|---|---|---:|---|---|---|---|
| security-spike-20260503T165136Z-84f918a9 | 20260503T165136Z-84f918a9 | 60 | F001 x4, F003 x5, F004 x3 | F003 | F001, F004 | scrap to manual review |
| analyst-spike | 20260528T040743Z-643d1793 | 48 | F001 x6, F002 x6, F003 x6, F004 x6, F005 x6, F006 x6, F007 x6, F008 x6 | F003, F006 | F003, F007 | unissued to manual review |
| analyst-spike | 20260528T043356Z-ee538fef | 60 | - | F003, F010 | F003, F010 | unissued to manual review |
| analyst-spike | 20260528T045032Z-d5b2eeb5 | 108 | - | F003, F008, F016 | F003, F008, F016 | unissued to manual review |
| analyst-spike | 20260528T050708Z-91be1106 | 144 | - | F008, F019, F020, F022 | F008, F019, F020, F022 | unissued to manual review |
| architect-spike | 20260528T051601Z-70c6ae97 | 48 | A001 x6, A002 x5, A003 x6, A004 x6, A006 x5, A007 x6, A008 x4 | A006 | A002, A008 | unissued to manual review |
| architect-spike | 20260528T055934Z-5f4d8ad4 | 48 | A001 x3 | A002, A004, A007, A008 | A002, A004, A007, A008 | halt-due-to-flakiness to halt |
| backlog-generator-spike | 20260528T062947Z-8fde7625 | 48 | B004 x2 | B003, B005 | B003, B004, B005 | unissued to manual review |
| critic-spike | 20260528T051928Z-4100a34b | 48 | C002 x1, C003 x3 | C002, C004 | C002, C003, C004 | unissued to manual review |
| devops-spike | 20260528T052250Z-1dff3514 | 48 | D001 x4, D002 x6, D003 x4, D004 x6, D005 x6, D006 x6, D007 x6, D008 x6 | D003, D006 | D001, D003, D006 | unissued to manual review |
| devops-spike | 20260528T060348Z-f0ab7234 | 48 | D005 x1, D006 x1 | D004, D005 | D004, D005, D006 | unissued to manual review |
| explainer-spike | 20260528T060332Z-498c156a | 48 | - | X007 | X007 | unissued to manual review |
| high-level-advisor-spike | 20260528T052626Z-e5ed2da2 | 48 | H003 x2, H008 x1 | H001, H003, H005, H007 | H001, H003, H005, H007, H008 | halt-due-to-flakiness to halt |
| implementer-spike | 20260528T055856Z-7562dce2 | 48 | M005 x1 | M002, M006 | M002, M005, M006 | unissued to manual review |
| independent-thinker-spike | 20260528T052950Z-3bc317ed | 48 | - | I001, I006 | I001, I006 | unissued to manual review |
| issue-feature-review-spike | 20260528T061958Z-d7d69065 | 48 | - | V001, V006, V007 | V001, V006, V007 | halt-due-to-flakiness to manual review |
| memory-spike | 20260528T061135Z-94708c8e | 48 | - | E007 | E007 | unissued to manual review |
| milestone-planner-spike | 20260528T061442Z-335228c3 | 48 | L001 x1 | L003 | L001, L003 | unissued to manual review |
| orchestrator-spike | 20260528T062631Z-6824ce15 | 48 | O008 x4 | O007 | O007, O008 | unissued to manual review |
| qa-spike | 20260528T053527Z-b63b87ea | 48 | Q001 x6, Q002 x5, Q003 x6, Q004 x4, Q005 x5, Q006 x3, Q007 x6, Q008 x1 | Q007, Q008 | Q002, Q004, Q005, Q007 | unissued to halt |
| qa-spike | 20260528T060742Z-a76d72b8 | 48 | Q004 x2 | Q001, Q002, Q004, Q005, Q006, Q008 | Q001, Q002, Q004, Q005, Q006, Q008 | halt-due-to-flakiness to halt |
| roadmap-spike | 20260528T060750Z-a2a4d040 | 48 | - | R004 | R004 | unissued to manual review |
| security-spike | 20260503T182553Z-eaa08f8d | 60 | F001 x5, F002 x5, F003 x6, F004 x3 | F001, F002, F003, F005 | F002, F004, F005 | halt-due-to-flakiness to manual review |
| security-spike | 20260528T035241Z-45e0c2f3 | 60 | F001 x6, F002 x6, F003 x6, F004 x3 | F003 | - | unissued to manual review |
| security-spike | 20260619T161735Z-ad60bbe5 | 144 | F001 x4, F002 x7, F003 x7, F004 x3, F011 x9, F012 x9, F013 x9, F014 x9 | F001, F013 | - | unissued to manual review |
| full | 20260619T161735Z-ad60bbe5 | | prefer-skill-form to inconclusive | agent 1.0000, skill 0.9167, baseline 0.9167 | CI (0.0, 0.2273), repeats () | differences ('F008', 'F010') |
| historical | 20260619T161735Z-ad60bbe5 | | prefer-skill-form to inconclusive | agent 1.0000, skill 0.9000, baseline 0.9000 | CI (0.0, 0.2778), repeats () | differences ('F008', 'F010') |
| security-spike | ff2936confirm | 240 | F001 x15, F002 x15, F003 x15, F004 x5, F011 x15, F012 x15, F013 x15, F014 x15 | F013 | - | unissued to manual review |
| full | ff2936confirm | | inconclusive to inconclusive | agent 1.0000, skill 1.0000, baseline 0.9167 | CI (0.0, 0.0), repeats () | differences () |
| historical | ff2936confirm | | inconclusive to inconclusive | agent 1.0000, skill 1.0000, baseline 0.9091 | CI (0.0, 0.0), repeats () | differences () |
| skillbook-spike | 20260528T055503Z-62c6a9c2 | 48 | - | - | - | unissued to manual review |
| task-decomposer-spike | 20260528T062309Z-c0ce5d7d | 48 | - | T001, T003 | T001, T003 | unissued to manual review |
