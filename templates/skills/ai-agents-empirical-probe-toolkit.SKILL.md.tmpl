---
name: ai-agents-empirical-probe-toolkit
description: "Six prove-it recipes: runtime-contract probes, guard calibration, eval A/B, docs-vs-reality audits, reproduce-on-main CI triage, negative-control tests. Use when you say `probe the runtime contract`, `calibrate this guard`, `prove it empirically`. Do NOT use for the portability plan (use `ai-agents-portability-campaign`) or evidence standards (use `ai-agents-validation-and-qa`)."
version: 1.0.0
license: Apache-2.0
metadata:
  distribution: repo-local
  routing:
    role: conditional-adjunct
    invoker: ai-agents-validation-and-qa
    trigger: ai-agents-validation-and-qa points here to probe an external tool's runtime behavior empirically
    user-facing: false
---

# AI Agents Empirical Probe Toolkit

<!-- vendor-portability: contributor-facing knowledge pack for the rjmurillo/ai-agents repo itself; intentionally references upstream paths (.agents/, .claude/, scripts/, build/) because its audience is repo contributors, not plugin consumers -->
This skill is the method library for replacing assumption with measurement. Every recipe exists because an assumption shipped here and became an incident. The house rule, from the Copilot hook payload-format incident: the cost of a probe is 15 minutes; the cost of assumption is a P0 (`.serena/memories/copilot-hooks-observations.md`).

Two terms used throughout:

- **Probe**: a minimal disposable artifact (a hook that dumps its environment, a script that captures stdin) run against the real pinned tool to observe what the tool actually does, instead of what its docs say.
- **Negative control**: a deliberately broken input run through the same harness as the passing case, proving the test or probe CAN fail. A check that cannot fail proves nothing.

## Triggers

- `probe the runtime contract`
- `calibrate this guard`
- `prove it empirically`
- `add a negative control`
- `docs versus reality audit`

## Recipe Selector

| Situation | Recipe | Related skill |
|-----------|--------|---------------|
| You are about to rely on undocumented tool behavior (cwd, env vars, stdin format) | 1. Runtime-contract probe | `agent-harness-reference` for settled contracts |
| You are shipping a detector, guard, or numeric threshold | 2. Guard/threshold calibration | ship your own post-ship telemetry; no shared monitor exists (ADR-084) |
| You changed a prompt, rule, or agent and claim it behaves better | 3. Behavioral A/B via eval harness | `benchmark-models` for cross-model comparison |
| You are about to write a command, path, or "matches X" claim into a doc or docstring | 4. Docs-vs-reality audit | `doc-accuracy` for full doc audits |
| A CI job failed on your PR | 5. Reproduce-on-main discriminator | `ai-agents-debugging-playbook` for symptom triage |
| You are writing a test for a generated artifact or contract | 6. Negative-control test design | `ai-agents-validation-and-qa` for the evidence bar |

## Process

Pick the recipe from the selector table. Each recipe states when to use it, the steps, and what invalidates the result. Worked examples with real repo paths are in [references/worked-examples.md](references/worked-examples.md).

### Recipe 1: Runtime-Contract Probe

**When to use**: before writing any code that depends on how an external tool invokes yours: working directory, environment variables, stdin payload shape, signal/timeout behavior. Mandatory when the vendor docs are silent, because this repo's docs-say vs reality gap has produced two P0s (the customer wedge incident, the payload-format incident).

**Steps**:

1. Write the hypothesis with exact strings: "Copilot CLI sets `COPILOT_PLUGIN_ROOT` for hook subprocesses", not "there is probably an env var".
2. Pin the tool version and record it (`copilot --version`, `claude --version`). A contract without a version is not a contract.
3. Build the minimal probe: a plugin/hook whose only job is to dump `os.environ`, `os.getcwd()`, and raw stdin to a file.
4. Run under a FOREIGN cwd and clean env. The customer wedge probe ran with cwd=/tmp, not from the plugin directory. Running from the plugin dir masks exactly the bug you are hunting.
5. Include a negative control: the form you believe is broken must fail under the same harness (bare `./hooks/...` resolved NO; anchored path resolved YES in the customer wedge probe).
6. Record the result in a decision memory: `.serena/memories/decision-<slug>.md` with Question, Conventional answer (docs, cited), First-principles position (measured), Evidence, Decision. Exemplar: `.serena/memories/decision-copilot-cli-hook-plugin-root-contract.md`.
7. Freeze the contract into a runtime-contract test (Recipe 6) so it survives you.

**Worked examples**: see [references/worked-examples.md](references/worked-examples.md), Recipe 1.

**What invalidates the result**: unpinned tool version; probe run from the artifact's own directory; env inherited from your dev shell instead of controlled; no negative control; extrapolating to a dimension the probe did not capture; inferring a name "by analogy" to a sibling tool.

### Recipe 2: Guard and Threshold Calibration

**When to use**: before shipping ANY detector, guard, or numeric threshold (file counts, thread counts, rework counts, similarity percentages). This repo's rule: a detector that cannot fire on the last 5 real PRs is not calibrated (`.project-toolkit/retrospective/2026-05-10-pr-1989-recursive-failure.md:153`).

**Steps**:

1. Take the last ~5 merged PRs as the sample. Real PRs, not synthetic fixtures.
2. Replay the detector against each and record the measured metric per PR.
3. Build the calibration table: threshold | PR | measured value | would it fire? Include the expected firing rate.
4. Run the guard on its own branch. A guard that never runs against the PR that ships it is unproven (the M5 failure in the recursive-failure retro).
5. If the detector fires on zero of five, the threshold is wrong or the metric is wrong. Fix before commit, and put the table in the PR description.
6. After shipping, watch how it performs in practice. There is no shared
   tier-classifier skill to route this through: the guard-maturity skill and
   its `EVENT=` telemetry consumers were retired under ADR-084
   once their producer was deleted. Build your own lightweight tracking if
   the guard is worth watching.

**Worked examples**: see [references/worked-examples.md](references/worked-examples.md), Recipe 2.

**What invalidates the result**: calibrating against synthetic or hand-picked PRs; changing the metric definition after building the table; sample PRs authored specifically to trip the guard; skipping the run-on-own-branch step.

### Recipe 3: Behavioral A/B via Eval Harness

**When to use**: any claim that a prompt, rule, or agent change improves behavior. "Reads better" is not evidence. ADR-057 (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md`) defines the acceptance gate; the harness lives in `scripts/eval/`.

**Steps**:

1. Write down predicted numbers BEFORE running: which scenarios flip, expected pass-rate delta. If you cannot predict, you do not yet have a hypothesis, you have a hope. The recursive-failure M1 mitigation was built on a premise nobody had checked; prediction-first would have exposed it (see `ai-agents-research-methodology`).
2. Dry-run first to validate inputs at zero API spend. This is the only no-spend path; there is no `--mock`:

   ```bash
   uv run python scripts/eval/eval-prompt-change.py \
     --prompt templates/agents/analyst.shared.md \
     --scenarios evals/_archive/agent-scenarios-v1/analyst-scenarios.json \
     --base-ref main --dry-run
   ```

3. Run the real before/after comparison (same command without `--dry-run`; the default `claude-api` cell reads `ANTHROPIC_API_KEY` from env or `.env`; add `--provider claude-subscription` to run on the `claude` CLI login with no API key). Security-critical prompts add `--security-critical` (5 runs, 100% pass required, per ADR-057).
4. For agent-vs-baseline comparisons:

   ```bash
   python3 scripts/eval/eval-agent-vs-baseline.py \
     --agent analyst --fixtures evals/analyst-spike/fixtures \
     --n-runs 3 --model claude-sonnet-4-6 --dry-run
   ```

5. Compare actuals to predictions. A surprise in EITHER direction is a finding: record it in a memory.

**Worked examples**: see [references/worked-examples.md](references/worked-examples.md), Recipe 3.

**What invalidates the result**: predictions written after seeing results; comparing runs across different models or scenario files; single-run verdicts on flaky scenarios (ADR-057 has a flakiness protocol; use it); editing scenarios and the prompt in the same experiment.

### Recipe 4: Docs-vs-Reality Audit

**When to use**: before writing any command, flag, path, or "matches/mirrors X" claim into documentation, a docstring, or a skill. Also when consuming docs: treat vendor and repo docs as hypotheses, not facts. The failure mode "Confident-incorrectness recurrence" in `.agents/governance/FAILURE-MODES.md` is the failure mode this recipe prevents.

**Steps**:

1. For every command you write: run it (read-only or `--help`) or verify the file exists first. Never transcribe from another doc.
2. For every "matches", "mirrors", "aligned with", or "same as" claim: apply `.claude/rules/canonical-source-mirror.md`. Cite the canonical path verbatim, quote the contract character-for-character (the regex, the exit codes, the schema), and document any intentional divergence, all in the SAME commit that introduces the claim.
3. For vendor docs: remember they were wrong by omission twice here (customer wedge env vars, payload casing). If the behavior is load-bearing, escalate to Recipe 1.
4. When you find stale docs, fix on contact or flag with path:line; do not silently work around them.

**Worked examples**: see [references/worked-examples.md](references/worked-examples.md), Recipe 4.

**What invalidates the result**: verifying existence but not behavior ("the file is there" does not mean "the flag works"); quoting a paraphrase instead of the verbatim contract; auditing the copy instead of the canonical source (ask which tree is source of truth; see the 2025-12-15 drift-direction story in `ai-agents-failure-archaeology`).

### Recipe 5: Reproduce-on-Main Discriminator

**When to use**: any CI failure on your PR, before you spend a minute debugging your diff. Check whether the identical failure exists on main first, then follow `ai-agents-debugging-playbook` for triage and bisecting. Record the near-miss in [references/worked-examples.md](references/worked-examples.md), Recipe 5, style.

### Recipe 6: Negative-Control Test Design

**When to use**: every runtime-contract test, and any test guarding a generated artifact (failure mode "Customer-facing artifact shipped without runtime verification" in `.agents/governance/FAILURE-MODES.md`). A test suite with no case that fails when the contract breaks is decoration.

**Steps**:

1. Build the test per the repo-local `ai-agents-generation-and-release` skill's `references/rule-generated-artifacts.md` (runtime-contract test, foreign cwd, real subprocess, contract env set explicitly) and avoid the self-referential form that `.claude/rules/canonical-source-mirror.md` names. The customer wedge first fix and the payload-format `test_shim_reads_snake_case_wire_format` both passed while wrong.
2. Add at least one negative control: run the known-broken form through the same harness and assert it FAILS. Exemplar: `tests/build_scripts/test_generate_hooks_runtime_contract.py` (`test_negative_control_bare_relative_path_fails`).
3. Add a load-bearing check: strip the contract precondition (unset the env var) and assert the passing case now fails, proving the anchor matters.
4. Cite the empirical contract (tool name + version + date) in the test module docstring, per the repo-local `ai-agents-generation-and-release` skill's `references/rule-generated-artifacts.md`.

**Worked examples**: see [references/worked-examples.md](references/worked-examples.md), Recipe 6.

**What invalidates the result**: negative control that fails for an unrelated reason (assert on the SPECIFIC failure); mocking the subprocess boundary you are supposed to be exercising; a "contract" docstring with no tool version.

### Scripts: check this skill's own claims

Run the flag check after editing Recipe 3. It parses `add_argument` calls in the eval scripts and does not execute them. Exit 1 names any flag this skill cites that the script does not declare. It does not check that a flag behaves as described.

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-empirical-probe-toolkit/scripts/cli_flags_check.py --repo .; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

List every instrument, including the `cited-paths` check and the drift check, with:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/ai-agents-empirical-probe-toolkit/scripts/instruments.py --repo . list; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

The list covers file existence only. It does not confirm that a `file:line` cite still lands on the quoted text.

## Anti-Patterns

| Anti-pattern | Why it burned us | Evidence |
|--------------|------------------|----------|
| Assuming a name or behavior by analogy to a sibling tool | First customer wedge fix invented `COPILOT_PLUGIN_ROOT` by analogy; happened to exist, was unverified for a full release | `.project-toolkit/retrospective/2026-06-02-pr-2205-customer-wedge-incident.md:49` |
| Self-referential tests (test asserts the author's own output) | Passed while every customer install was wedged | same retro, `:83` |
| Shipping thresholds chosen by intuition | M4 threshold 6 vs repo max 4: could never fire | `2026-05-10-pr-1989-recursive-failure.md:70` |
| Building guards without asking "would this have caught real history?" | Round-cap guards: 0/35 of their own fix commits prevented | `2026-05-05-pr-1887-iteration-paradox.md:199` |
| Trusting vendor docs for load-bearing behavior | Docs omitted the plugin-root env vars AND the payload casing rule | `decision-copilot-cli-hook-plugin-root-contract.md` |
| Probing one dimension, claiming the whole contract | Customer wedge probe captured env+cwd; stdin casing bug shipped anyway | `2026-06-02-issue-2290-copilot-hook-payload-format.md:71` |
| Predicting results after seeing them | Post-hoc "as expected" is unfalsifiable; see the eval gate | ADR-057 |
| Debugging PR code for a failure that exists on main | Time burned on misattributed pre-existing bugs | `.serena/memories/ci-infrastructure-observations.md:8` (`check if the failure exists on main`) |

## Verification

Before claiming a probe, calibration, or eval result:

- [ ] Tool version pinned and recorded next to the result (probe without a version is folklore).
- [ ] Negative control ran through the same harness and failed for the specific expected reason.
- [ ] For thresholds: calibration table from the last ~5 real merged PRs is in the PR description, and the guard ran on its own branch.
- [ ] For evals: predicted numbers were written down before the run; `--dry-run` validated inputs first.
- [ ] Result recorded where it survives the session: decision memory (`.serena/memories/decision-<slug>.md`) or a runtime-contract test, not just chat.
- [ ] Every command in your write-up was executed, not transcribed.

## Provenance and Maintenance

See [references/provenance.md](references/provenance.md) for sources and re-verification one-liners for every fact in this skill. `reverify.json` holds the machine-checked claims. Run the drift check:

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/skill-bootstrap/scripts/bootstrap_drift.py check --repo . --skills-root .claude/skills --name ai-agents-empirical-probe-toolkit --require; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```
