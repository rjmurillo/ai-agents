# Test Rationale and Maintenance

Loaded when you change the `test` skill, or when a script purpose or exit code in SKILL.md is unclear. SKILL.md keeps every gate, verdict rule, and stop rule.

Migrated from `.claude/commands/test.md` under ADR-064, which makes skills the
single user-invocable surface.

## Scripts

| Script | Purpose | Exit codes |
|--------|---------|------------|
| `doc_accuracy_trigger.py` | Decides whether Gate 5 composes `doc-accuracy`. Emits JSON. | `0` decision emitted, `2` config error or blank diff base |
| `check_style.py` | Checks code style. | `0` compliant, `1` script error, `10` violations |
| `validation_record.py` | Checks the `/build` Phase 2b record. Helpers: `relocation_collector.py`, `relocation_evidence.py`, `trigger_recheck.py`. | `0` passed, `1` defects, `2` config error |

## Verification

The last five checklist items. SKILL.md keeps the first two.

- [ ] Every finding cites `file:line`, and every security finding cites a CWE
- [ ] A CRITICAL_FAIL in one gate did not stop the remaining gates
- [ ] Each test failure was diagnosed by hypothesis before any code changed
- [ ] Gate 5 ran both triggers; a skip quotes its reason, an activation carries the `dx-review` and `DOC ACCURACY` reports
- [ ] Gate verdicts synthesized into one overall verdict via quality-grades

## Principles

- **Testability is design feedback**: Hard to test means poor encapsulation, tight coupling, Law of Demeter violation, weak cohesion, or procedural code.
- **Tests are proof**: A passing test is evidence. A missing test is a gap in knowledge.
- **Hypothesis-driven debugging**: When a test fails, form a hypothesis before changing code. Verify the hypothesis. Then fix.
- **Defense in depth**: Assume the happy path works. Focus on failure modes.

## Anti-Patterns

| Avoid | Why | Instead |
|-------|-----|---------|
| Stopping at the first CRITICAL_FAIL | Findings are additive, so an early stop hides the rest and buys a second round | Mark the overall verdict and keep running the gates |
| Running all six gates on a docs-only diff | Burns five agent invocations on dimensions the diff cannot affect | Classify in Step 0 and skip |
| Writing a DX checklist into Gate 5 | Duplicates `dx-review` and drifts from its eight-dimension contract | Run `dx_trigger.py`, then compose `dx-review` |
| Skipping `doc-accuracy` because only code changed | Code can make prose stale | Pass each verified effect to the trigger |
| A finding with no `file:line` | The reader cannot act on it, and it cannot be verified or refuted | Cite the location, and a CWE for security findings |
| Changing code to make a red test pass | Fixes the symptom and often moves the defect | Form a hypothesis, verify it, then fix |
| Treating a passing suite as proof of coverage | A green run says the tests that exist pass, not that the risky paths have any | Check error paths and edge cases per Gate 1 |

## References

- [QA impact analysis](qa-impact-analysis.md) and [test quality patterns](qa-test-quality-patterns.md) serve the `qa` agent. This skill's gates do not use them.

## Extension Points

- **A seventh gate.** Add a `## Gate 7` section, a row in the Step 0 type table,
  and a row in the output table together, so a gate cannot run unreported.
- **New PR type.** Step 0's table maps patterns to gates; a new file class is a
  new row, not new prose.
- **Different synthesis.** Process step 5 delegates to `quality-grades`. A
  project scoring differently swaps that one call.
