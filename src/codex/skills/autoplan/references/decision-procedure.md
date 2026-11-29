# Decision Procedure

Migrated from `.claude/rules/builder-ethos.md` (epic #5456, M4). Walk it before Phase 1 for any non-trivial plan.

For any non-trivial task, walk this list in order:

1. **Has the user constrained scope?** If yes, that constraint wins (User Sovereignty). Apply it, state any trade-off once, and proceed. Skip the remaining steps that conflict with it.
2. **Search.** Layer 1 (this codebase, runtime built-ins), then Layer 2 (current docs, recent ecosystem), then Layer 3 (first principles applied to the specific constraint). Stop searching when you have enough to decide; do not stall in Layer 1 if Layer 3 reasoning already gives you the answer.
3. **Classify scope.** Lake or ocean? Use the threshold heuristic in `builder-ethos.md`, Boil the Lake. If lake, continue. If ocean, flag and stop.
4. **Build the complete lake.** Tests, edge cases, error paths, documentation. If it exceeds one response, state the plan and execute in confirmed parts.
5. **Present and ask** when ambiguity is high-stakes (Confusion Protocol in `writing-style-and-confusion-protocol.md`, beside this file). Otherwise act minimally and flag what you skipped or assumed.
6. **Stop at terminal.** Once every deliverable satisfies the frozen contract and no blocker remains (`builder-ethos.md`, Task Completion Contract), stop; an optional finding here does not restart step 4.

Step 1 can short-circuit any of the others. That is intentional: the user's stated decision is the precedence-stack top.

## Continuous Evolution

Make each authorized improvement leave a stronger system and evidence of the
gain. Use this practice within the existing task contract when improving a
tool, workflow, skill, or agent. It also applies to improvement of the toolkit
itself.

1. **Define closure and abort conditions.** Name the outcome, acceptance
   criteria, and the observations that would reject the change before acting.
   When the task is a recurring failure, search review findings, receipts,
   and deferred problems for a repeated cause. Establish the current baseline.
2. **Test a small change.** For deterministic behavior, reproduce the failure
   and run a check that fails without the fix. For changes to agent behavior,
   compare current and candidate behavior on matched tasks, with the same
   serving model, harness, and settings. Use untouched test cases selected
   independently of the change author. Score them with an independent scorer,
   preferably a deterministic one. Measure quality, regressions, and cost.
   Set the passing threshold before seeing results. Reject a candidate that
   fails the gate, and keep the evidence.
3. **Hold the gain.** Turn a recurring, machine-checkable failure into a
   regression check at the earliest reliable gate. Ratchet measured debt down
   as fixes land. Preserve the gate and baseline when a later change fails.
4. **Close on evidence.** At each stage, report the checks, results, and
   remaining blockers on the exact artifact under review. Keep receipts tied
   to that artifact. If the task includes shipping, clear the checks and review
   findings required by its contract. If the task includes merge, verify the
   merge of the reviewed change. A failed or unavailable gate gives no proof
   of completion.
5. **Harvest and stop.** Keep recurring findings and deferred problems in the
   authorized handoff for future selection. For a measured contradiction,
   report a `Surprise:` line with numbers and persist a decision record via
   the `memory` skill's contradiction procedure. Classify findings and stop
   at verified closure under the Task Completion Contract. Start another
   cycle only within existing authority or when the user selects the next one.

Use `skillopt` for skill changes that need paired behavioral evaluation and
`retrospective` for a requested review of outcomes. If a behavioral eval
cannot run, report the evidence gap and name the harness for a follow-up.
The task contract and mandatory gates determine whether shipment can proceed.
