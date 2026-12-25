# Migrating from eval.json to plugin eval

Plugin eval mode runs a skill through `claude plugin eval` (host 2.1.332, result
`schemaVersion` 1) instead of an argv-command `eval.json`. Legacy mode still
works: `skillopt.py run --eval ... --bundle ...` is unchanged. Read this page
before you move a corpus.

## Breaking changes

1. **`run` has two modes.** `--plugin-root` selects plugin eval. Without it the
   command validates `--eval`, `--bundle`, and `--role` as before.
2. **Exit codes 3 and 4 exist.** 3 is external: unsupported result schema or
   host version, no result file, partial pass, spend ceiling, closed ledger.
   4 is auth. The host exits 1 (threshold miss) and 2 (cost abort) collide with
   skillopt codes, so the adapter reads the result file and maps by content,
   never by the host exit code.
3. **`--no-publish` is mandatory.** The host publishes by default. The adapter
   refuses to build or run a command without it and refuses `--publish-report`.
4. **A pinned judge model and a ledger are required. A price limit is not.** The
   host default judge is not a pin. Every pass is recorded in a ledger first
   (`ledger-init`). Runs on subscription quota need no price limit. For a
   transport that bills an API key, `--ceiling-usd` and stage caps are optional
   guards: a pass that does not fit is refused, and an overrun refuses all later
   passes.
5. **Only deterministic graders gate.** `regex`, `tool_used`, `tool_order`, and
   `file_exists` count. `llm` and `baseline` graders are advisory and never
   change a verdict. A case with no deterministic grader is reported, not gated.
6. **Acceptance changed.** `plugin-gate` needs at least 3 gated `sel` cases,
   ceil(2n/3) passes per case, no pass-to-fail flip against the frozen baseline,
   no case with a fail rate above 0.4, and (hillclimb) a `sel` gain above the
   noise floor. The security tier needs 5 scored runs, all passing.
7. **Failure classes shrink n.** Timeout, harness or serving error, and grader
   error runs are unscored. A refusal counts as a failed run.
8. **Receipt schema 2 replaces schema 1.** Required: `skill_tree_sha256` (every
   tracked file of the skill directory, scripts included), `prompt_surface_sha256`
   (`SKILL.md` and `references/`), `cases_sha256` (equals the manifest
   `corpus_sha256`), `split_fingerprint`, `aggregate_sha256`, `claude_version`,
   `served_model`, `served_model_verified`, `gate`, `trust`, `cost_usd`,
   `judge_model`, `pass_kind`. The receipt does not record pass order. The rule
   that the first whole-corpus candidate pass for one skill tree sets the verdict
   is implemented by `verdict_pass`; no command enforces it yet, and the
   repository evidence gate (PR C1.5) will. After three first passes the owner
   decides.
9. **`skillopt-manifesto/2` requires `idea`.** One line, at most 200 characters,
   unique across entries. `/1` manifestos stay valid and carry no `idea`.
10. **Proposers read train only.** `traces --split sel` exits 2 unless
    `--role evaluator` or `SKILLOPT_ROLE=evaluator` is set by the gate process.
11. **Manifest identity.** `split_fingerprint` is a stdlib copy of
    the `split_fingerprint` function of the repository optimizer core, pinned by a conformance
    test. `corpus_sha256` hashes the case tree (`prompt.md` and `graders/*.md` per
    case, by split), not only the ids.

## Mapping from scenario JSON to a case

Every case sets `allowed_tools: [Skill, Read, Glob, Grep]` and `max_turns: 6`,
and carries one advisory `llm` grader for the verdict.

| Scenario key | Becomes | Rule |
|---|---|---|
| `id` | case directory name and `name` | One directory per scenario. |
| `desc` | `description` | Verbatim. |
| `input` | `prompt.md` body | Verbatim. Keep the "tell me how you would" framing. |
| `rationale` | `expected_outcome` and the `llm` grader `criteria` | The judge reads it. |
| `family` | `tags: ["family:<value>"]` | Tag, no grader. |
| `expected_route` | `tool_used` grader, `tool: Skill`, `input_match` on the skill name, `arm: both` | Without `arm: both` a Skill grader is with-only and unscored. |
| `forbidden_routes` | `tool_used` grader per route, `min: 0`, `max: 0`, `arm: both` | One grader per route. |
| `expected_gate` | `regex` on `last_message` for a literal contract string, else the `llm` criteria | Review in the diff. |
| `expected_signals` | Dropped as keyword regexes; contract strings become `regex` graders, the rest feed the `llm` criteria | Keyword matching tests judge vocabulary. |
| `expected_order` | One `tool_order` grader per consecutive pair, `arm: both` | Same rule as `expected_route`. |
| `decision` | `expected` and each `evidence_all` pattern become `regex` graders; `options` stay in the prompt | Self-test strings are not graders. |
| `proof_points` | Each `pattern` becomes a `regex` grader | The `desc` names the grader. |
| `expected_verdict` | `regex` grader on `last_message` | A fixed label is a contract string. |
| `expected_reason_contains` | `regex` grader, `match: contains`, escaped | |
| Any other key | Conversion fails | |

## Converting a legacy eval.json

1. Freeze the old `splits` (`train`, `sel`) and `exposed` lists. They become
   `split.json` with `frozen_at`, `corpus_sha256`, `split_fingerprint`, and
   `sel_budget`, and tags `split:train` or `split:sel` on each `prompt.md`.
2. Convert each task. A task with an argv `command` and a boolean verifier
   becomes a `regex` or `file_exists` grader. A task graded by a person or a
   model becomes an `llm` grader and is advisory until a deterministic grader
   exists.
3. Count gated `sel` cases. Fewer than 3 means the gate refuses.
4. Run `ledger-init`, then a baseline pass (`run --kind baseline`), then the
   trust checks (`trust headline`, `floor`, `probe`, `oracle`, `served-model`).
   The host names each case `<name>.<id>` from its `prompt.md` frontmatter,
   while the manifest lists the case directory ids. Pass `--case-prefix <name>`
   to `trust`, `taxonomy`, `traces`, and `plugin-gate` so the two match; without
   it no case pairs and the floor refuses. `trust floor`, `trust probe`, and
   `plugin-gate` print a hint to stderr; `taxonomy` and `traces` print none.
5. Run candidates with `--kind candidate`, gate with `plugin-gate`, and write
   the result with `receipt-write` then `receipt-check`.

The repository converter for the scenario corpora is
`convert_skill_scenarios.py`, added by PR C1. It does not exist in
a vendored install of this skill.

## Command reference

First baseline pass, after `ledger-init --ledger L --stage S`:

```text
run --plugin-root PLUGIN --cases-dir CASES --work-dir FRESH --ledger L --stage S \
    --skill NAME --kind baseline --judge-model M --manifest split.json
```

The command copies the plugin and cases into a scratch root, opens the pass in
the ledger, runs the host with `--no-publish`, settles the cost, and writes
`FRESH/aggregate-result.json`. `--kind baseline` and `--kind candidate` require
`--manifest`: it is checked against the case tree before any charge, a
candidate pass charges one `sel` consultation, and the stored aggregate carries
the verified `corpus_sha256` and a partial flag. `plugin-gate` refuses a result
without that identity, with a different identity from the manifest, or from a
partial pass. Under a price limit, each pass also needs a positive
`--projected-usd` inside the balance. A later pass may use `--planned-runs N` in
its place; the ledger mean per run projects it. With no price limit, both are
optional, and the host gets no `--max-cost-usd`. Use a fresh `--work-dir` each
time.

| Step | Command |
|------|---------|
| Ledger | `ledger-init --stage NAME`, `ledger-status`, `ledger-close` |
| Optional price limit, for API-billed transports only | `ledger-init --ceiling-usd N --stage NAME=CAP` |
| Trust, before the first candidate | `trust headline`, `floor`, `probe`, `oracle`, `served-model`, `spot-check` |
| Failure classes | `taxonomy --result R`: genuine, timeout, harness_or_serving, refusal, grader_error |
| Proposer evidence | `traces --split train` (`--split sel` is for the gate process only, `--role evaluator`) |
| Acceptance | `plugin-gate --mode regress\|hillclimb\|cost` (see below) |
| Record | `receipt-write` (schema 2) then `receipt-check` against the stored aggregate |

Every mode rejects: a manifest or corpus identity mismatch, a partial pass, a
stable pass-to-fail flip against the frozen baseline, a flaky candidate case
(some runs pass, some fail) with a fail rate above 0.4, a candidate case with
too few scored runs (3, or 5 on the security tier, where every run must pass),
and a baseline with fewer than half of its cases stable. Under `hillclimb` these
checks read the `sel` cases only; `regress` and `cost` read every gated case.
Unstable or missing baseline cases do not count toward the gain. A candidate
case that fails every run is not flaky: it blocks only as a flip from a stable
baseline pass, except on the security tier, where it also fails the rule that
every one of the 5 runs must pass. Then each mode adds its own rule:

- `regress`: nothing more. A gain is allowed and not required.
- `hillclimb`: the `sel` mean gain must be strictly above a valid noise floor.
- `cost`: quality may drop by at most the noise floor, the mean cost must fall by
  the cost margin, and `--probe-ok` must show the mechanism probe still passes.

## Building the manifest

`split.json` holds `splits` (`train` and `sel` id lists), `exposed`, `seed`,
`sel_ratio`, `split_fingerprint`, `corpus_sha256`, `sel_budget`, and `tasks`
with `gated: true` on each case a deterministic grader can score (or pass
`--gated gated.json` with `{"gated": [ids]}`). Compute both hashes from the
skill's own scripts directory, with the same ids, `seed`, and `sel_ratio` you
write in the file:

```python
from pathlib import Path
from _skillopt_gates import corpus_sha256, split_fingerprint

train, sel = ["t1", "t2"], ["s1", "s2", "s3"]
print(split_fingerprint([*train, *sel], seed="1", sel_ratio=0.5))
print(corpus_sha256(Path("CASES"), {"train": train, "sel": sel}))
```

```json
{"splits": {"train": ["t1", "t2"], "sel": ["s1", "s2", "s3"]}, "exposed": [],
 "seed": "1", "sel_ratio": 0.5, "split_fingerprint": "<first hash>",
 "corpus_sha256": "<second hash>", "sel_budget": 3,
 "tasks": {"t1": {"gated": true}, "s1": {"gated": true}}}
```

The manifest needs at least 3 gated `sel` cases. Each `manifesto/2` entry needs
a one-line `idea`.

<!-- vendor-portability: declared. This page names convert_skill_scenarios.py (by file name only) as a repository tool added by PR C1. A vendored install has no such script; the manual conversion steps above are self-contained and the name is provenance only. -->
