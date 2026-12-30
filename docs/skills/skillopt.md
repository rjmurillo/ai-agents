# skillopt

Improves a skill, agent file, or prompt through small patches and a held-out, per-task acceptance gate. A candidate lands only when it adds at least one held-out pass and loses none. With no scored eval set there is no gate, and no edit.

## When to use it

- You have a skill, agent file, or prompt with a scored eval set and want a measured improvement.
- A skill keeps failing the same way.
- A ruling, a measured failure, or an audit changed a rule, and every file that states the rule must change with it.
- Trigger phrases: `optimize this skill`, `make this skill better`, `compress these skills safely`, `tune this prompt against an eval`.

## When not to use it

- You want to create or route skills: use [`skillforge`](skillforge.md) instead.
- You want to decide skill placement or compress markdown with no eval: use [`context-optimizer`](context-optimizer.md) instead.
- You have no scored eval set and no recorded ruling, failure, rate, or audit. The skill stops and says so.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:skillopt optimize the skill at .claude/skills/pr/references/respond.md using eval.json
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/skillopt`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /skillopt skill to ...`.

The skill checks five preconditions: a target file, a scored eval set with a held-out `sel` split, a named canonical owner, two isolated runners, and, for a skill target, a [`context-optimizer`](context-optimizer.md) placement check. The analyzer reads `SKILL.md` only. If it returns Passive Context and `scripts/` holds no actions, the skill stops and reports it before any rollout. The author of the candidate must not see the `sel` tasks, verifiers, or results. If your harness cannot give you two isolated runners, do not run this skill.

## What you get

- A gate verdict from `pair-gate`. `ACCEPT_PARETO` means at least one held-out gain, no held-out regressions, and every result a literal boolean.
- Other verdicts: `REJECT`, `REJECT_UNVERIFIED`, `REJECT_NULL_CONTROL`, and `REJECT_CEILING` (the incumbent already passes every `sel` task, so no candidate can win; the edit is not bad and is not buffered).
- A kept evidence trail: incumbent, candidate, patches, results, hashes, and `rejected.jsonl`.
- `ACCEPTED_NOT_DEPLOYED` when you stop short of promotion. An eval-workspace candidate is never called installed.
- `CHANGED_NOT_PROPAGATED` for a changed rule until the record check finds no open item.

## Advanced use

One step: baseline, budget (`budget --step T --total N` prints the cosine-decayed patch cap), reflect on `train` evidence only, `buffer-check`, `apply` to a candidate, re-roll every task, then `pair-gate`. Never edit the target by hand, because the gate would not see the edit.

From the root of a checkout of this repository:

```bash
uv run python .claude/skills/skillopt/scripts/skillopt.py --help
uv run python .claude/skills/skillopt/scripts/skillopt.py budget --step 0 --total 5
uv run python .claude/skills/skillopt/scripts/skillopt.py hash target.md
uv run python .claude/skills/skillopt/scripts/skillopt.py pair-gate --eval eval.json --incumbent-results incumbent_results.json --candidate-results candidate_results.json
uv run python .claude/skills/skillopt/scripts/mine_sessions.py sources
uv run python .claude/skills/skillopt/scripts/change_record.py check --repo . --record change.json
```

Subcommands: `budget`, `apply`, `run`, `gate`, `pair-gate`, `efficiency-gate`, `report`, `score`, `hash`, `buffer-check`, `buffer-add`, `weakness-check`, `manifesto-check`, `manifesto-verify`, `pin`, `pin-check`, `proposer-check`, `where`, and for plugin eval mode `trust`, `taxonomy`, `traces`, `plugin-gate`, `ledger-init`, `ledger-status`, `ledger-close`, `receipt-write`, `receipt-check`.

`apply` runs skillforge's `lint_skill_frontmatter.py` on the incumbent and the candidate. It exits `2` when the candidate adds a MUST failure the incumbent did not have, such as a SKILL.md over the byte cap or frontmatter the stdlib parser refuses. New SHOULD findings print as warnings.

| Command | Exit codes |
| --- | --- |
| `budget`, `apply`, `score`, `buffer-add` | `0` success, `2` usage or validation error |
| `gate`, `pair-gate` | `0` accept, `1` reject, `2` usage or validation error |
| `efficiency-gate` | `0` `ACCEPT_EFFICIENCY`, `1` reject, `2` usage error |
| `run` (legacy, `--eval` and `--bundle`) | `0` results written, `1` a task `UNVERIFIED`, `2` refused or invalid |
| `run --plugin-root` (plugin eval) | `0` pass settled and headline matches, `1` headline mismatch or manifest refused, `2` usage or config, `3` external (host schema or version, no result, partial pass, a price limit you set), `4` auth |
| `trust`, `plugin-gate` | `0` check passed or `ACCEPT`, `1` check failed or reject, `2` usage error, `3` unsupported result schema |
| `taxonomy`, `traces`, `ledger-init`, `ledger-status`, `ledger-close` | `0` success, `2` usage error (`traces --split sel` from a proposer is `2`) |
| `receipt-write`, `receipt-check` | `0` written or bound, `1` receipt does not bind its aggregate, `2` usage error |
| `hash --expect SHA` | `0` match, `1` `MISMATCH` |
| `buffer-check` | `0` `KNOWN-BAD` (discard), `1` `NOVEL` (proceed) |
| `weakness-check`, `manifesto-check`, `pin` | `0` valid, `2` usage or validation error |
| `manifesto-verify` | `0` `PREDICTIONS_HELD`, `1` `PREDICTION_FALSIFIED` or `PREDICTION_UNVERIFIED`, `2` invalid |
| `pin-check` | `0` `MATCH`, `1` `MISMATCH`, `2` invalid |
| `proposer-check` | `0` `CAPABLE`, `1` `LIGHTWEIGHT` or `UNKNOWN` (warning), `2` usage error |
| `change_record.py check` | `0` `PROPAGATED`, `1` `CHANGED_NOT_PROPAGATED` with open items, `2` invalid record or git error |

`buffer-check` is inverted on purpose, so branch on the printed word, never on `&&`.

**Instruction changes.** The held-out gate cannot say that an owner reversed a rule. For a change that recorded evidence already settled, the skill sorts it into one of six types: `ruling-reversal`, `superseded-route`, `escalation-path`, `failure-rule`, `gate-threshold`, and `schema-drift`. You write a JSON change record with the evidence, the files that carry the rule, the retired phrases, and a before and after result. `change_record.py check` then looks for the retired phrases in every file that git tracks or could add, and lists each open item. It ignores case, line breaks, quotes, and Markdown marks. A file, link, or nested repository that it cannot read is an open item, and so is a carrier that you did not commit. It edits nothing and never runs the command in the record. It does not read open branches, and it finds only the wordings you list. When the changed text has an eval set, you also run that set on the old and the new text. See [`references/instruction-changes.md`](../../src/claude/skills/skillopt/references/instruction-changes.md).

**Evidence-driven edits.** Before proposing, check the proposer model with `proposer-check` and cluster failing train tasks into verifier-grounded patterns (`weakness-check`). Each patch carries a manifesto entry: failure evidence, root cause, targeted fix, predicted fixes, and at-risk regressions (`manifesto-check`). After the re-roll of an accuracy edit, `manifesto-verify` scores those predictions on train results. An efficiency-only edit skips the manifesto. At baseline, `pin` records sha256 digests of the eval set and of each verifier or tracer you pass as a `--surface`, plus the model name as text. Pass any effort or budget config file as a surface to pin it too. When `eval.json` names the pins file, `pair-gate` and `efficiency-gate` exit `2` if a pinned file changed. Only `pin-check --model` compares the model name. Read [`references/evidence-manifesto.md`](../../src/claude/skills/skillopt/references/evidence-manifesto.md).

**Plugin eval mode.** When the target ships in a plugin, `run --plugin-root PLUGIN --cases-dir CASES` runs `claude plugin eval` in a scratch root, always with `--no-publish`, with a ledger that records each pass (`ledger-init`) and a pinned judge model. The ledger sets no price limit unless you pass `--ceiling-usd` or a stage cap, an optional guard for a transport that bills an API key. Only deterministic graders gate (`regex`, `tool_used`, `tool_order`, `file_exists`); `llm` and `baseline` graders are advisory. `trust` checks the headline recompute, noise floor, mechanism probe, oracle and known-bad runs, served model, and a train-only judge spot-check. `taxonomy` counts runs by failure class. `--kind baseline` and `--kind candidate` need `--manifest`, and the stored aggregate carries the verified corpus identity. `plugin-gate` (`regress`, `hillclimb`, `cost`) refuses a mismatched corpus identity or a partial pass, blocks a stable pass-to-fail flip, a flaky candidate case with a fail rate above 0.4, and a candidate case with too few scored runs. Under `hillclimb` these checks read the `sel` cases only, and a `sel` gain inside the noise floor also blocks. `regress` and `cost` read every gated case; it needs at least 3 gated `sel` cases. `traces --split sel` is refused for a proposer. `receipt-write` records one aggregate as receipt schema 2. It does not record pass order, and no command enforces the first-pass verdict rule yet; `verdict_pass` implements it and the repository evidence gate (PR C1.5) will call it. Manifesto `/2` entries need a one-line `idea`. Read [`references/migrating-to-plugin-eval.md`](../../src/claude/skills/skillopt/references/migrating-to-plugin-eval.md) for every breaking change and the `eval.json` conversion steps.

For regression-only agent evidence, `trust floor --regression-only` uses every gated case for the noise-floor denominator. Without this flag, the check still needs gated `sel` cases.

Agent receipt provenance checks require a nonempty served model. An unverified model must match the recorded `pinned_model` in the bound aggregate. The agent runner `evals/agents/run.py` records `pinned_model` from the host `--model` flag after `--`. A pass without that flag records no `pinned_model`, so only a verified served model can certify it. `receipt-write --agent-file` and `receipt-check --agent` check this evidence, and also refuse an aggregate in which a with-arm run has no recorded class. A matching fallback is an attestation, not proof of the served model.

Agent evidence stores each run class. Only the agent runner `evals/agents/run.py` records classes, after its paid-pass tree and staging checks. For each paid `--agent` pass it reads each local trace and writes the class to the run's `skilloptClass` field before the aggregate is normalized and hashed, then writes `<out>/aggregate-result.json`. A run with no readable trace is stored as `unknown`, and the runner prints a warning. `skillopt run` stores no class. The traces stay out of git. For an agent, only genuine runs are scored. A refusal counts as neither a pass nor a fail. The run fields win over the stored class: a run whose fields show a timeout, a harness or serving error, or a grader error takes that class. For a run whose fields look genuine, a stored class other than `genuine` or `refusal`, or none, is `unknown`. A refusal or an unknown run makes the case inconclusive, and the repository gate then refuses the pass, whatever the eligible score. `taxonomy --agent` reports the attempted, eligible, refused, unknown, and other unscored counts for each case. `trust floor --agent` scores by the same rules as the gate, and refuses the floor when a gated case is inconclusive. The host names each case `<name>.<id>`, while the manifest and the gate use the case directory id, so pass `--case-prefix <name>` to `trust`, `taxonomy`, `traces`, and `plugin-gate`. Without it no case pairs, and the floor, the probe, and `plugin-gate` refuse; the command prints a hint to stderr. The flag is opt-in so the skill path keeps its default behavior (ADR-057 Amendment 2026-12-02 item 5). Skill evidence keeps the old rules: a refusal found in a trace counts as a failed run.

**Nondeterministic scorer.** Set `"scorer": "nondeterministic"` in the manifest and rerun the byte-identical incumbent into `null_results.json`. Pass `--null-results`, `--incumbent-sha256`, and `--null-sha256` to `pair-gate`. A gain the no-op also produced is noise.

**Before promotion.** Run `pair-gate --split train` and review lost training passes. Promote to the canonical source, hash it against the accepted candidate, regenerate mirrors, run the owner's tests, and confirm the live copy hashes to the canonical file.

**Protected sections.** Fence guidance that edits must never touch between `SLOW_UPDATE_START` and `SLOW_UPDATE_END` comment markers.

**Finding targets.** `mine_sessions.py` (`sources`, `rank`, `tasks`, `collect`, `merge`) ranks skills by usage and a weak correction signal. A correction nominates a candidate; confirm the defect in the target and in two sessions first. Session data stays local.

**Descriptions.** Output-quality rollouts do not measure activation, so score a description change on trigger rate. Read [`references/description-optimization.md`](../../src/claude/skills/skillopt/references/description-optimization.md) first.

The gate compares incumbent against candidate. It never measures skill against no skill; that baseline lives in [`skill-bootstrap`](skill-bootstrap.md) (`bootstrap_eval.py score`). The method is from arXiv:2605.23904.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`skillforge`](skillforge.md): creates and routes skills; hand back a first draft here.
- [`skill-bootstrap`](skill-bootstrap.md): measures a skill against no skill, and finds the kinds of instruction change a team repeats.
- [`skill-doctor`](skill-doctor.md): produces candidates for skillopt to evaluate.
- [`context-optimizer`](context-optimizer.md): placement and compression with no eval.
- Source: [`SKILL.md`](../../src/claude/skills/skillopt/SKILL.md)
- Eval set format: [`eval-set-format.md`](../../src/claude/skills/skillopt/references/eval-set-format.md)
- Moving to plugin eval: [`migrating-to-plugin-eval.md`](../../src/claude/skills/skillopt/references/migrating-to-plugin-eval.md)
- Eval authoring: [`eval-authoring.md`](../../src/claude/skills/skillopt/references/eval-authoring.md)
- Evidence files and read-only pins: [`evidence-manifesto.md`](../../src/claude/skills/skillopt/references/evidence-manifesto.md)
- Judge grading discipline: [`judge-grading-discipline.md`](../../src/claude/skills/skillopt/references/judge-grading-discipline.md)
- Edits and reports to avoid: [`anti-patterns.md`](../../src/claude/skills/skillopt/references/anti-patterns.md)
- Setup with PowerShell and no Bash: [`windows-powershell-setup.md`](../../src/claude/skills/skillopt/references/windows-powershell-setup.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
