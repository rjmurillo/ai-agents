# ADR Debate Log 3: Capability Ownership and the Artifact Dependency DAG

Record under review: `.project-toolkit/architecture/ADR-110-capability-ownership-dag.md`
Tracker: issue #8117.

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-110-debate-log-2.md`
- **Outcome**: Consensus
- **Final Status**: accepted

## Scope

The change adds a 2026-12-23 amendment to section 7. A shared agent source can
now include partials, so the record's statement that the generator reads it
without expansion is no longer true. The gate the record names,
`scripts/validation/check_capability_graph.py`, now expands that body before it
compares. That touches executable enforcement, so the full six-seat panel ran.

Each seat received one brief with the diff, the measurements, and the known
out-of-scope items. No seat saw another seat's findings.

## Round 1 Summary

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit |
| critic | Disagree-and-Commit |
| independent-thinker | Disagree-and-Commit |
| security | Accept |
| analyst | Disagree-and-Commit |
| high-level-advisor | Disagree-and-Commit |

### Key Issues Addressed

- **architect, analyst**: the draft said two sentences are stale. Only one is.
- **architect**: "owner text pasted into an agent partial is still a finding" was
  too broad. The gate sees only a partial that a capability-declaring `shared.md`
  includes.
- **critic, analyst, high-level-advisor**: `eval-reviewer-asymmetry.py` and
  `eval_third_party_gap_replay.py` would send the model a literal tag.
- **independent-thinker, analyst**: `build/generate_agent_catalog.py` counted the
  lines of the unexpanded file.
- **independent-thinker**: a VS Code hash taken through `build_all.py` does not
  prove expansion, because that path renders VS Code from the Copilot source.
- **security**: `{{ > slug}}` with a space passed the tag check and shipped as text.
- **high-level-advisor**: the README layout failed MD041, and the steps omitted the
  required `docs/agents/` page.

### Major Changes Made

- The amendment names one stale sentence and states the exact comparison scope.
- `variance-control.py` and `eval-agent-vs-baseline.py`, which take any agent name,
  expand the source. The four runners that read fixed agents keep a raw read.
  `test_agents_that_an_eval_reads_raw_keep_a_verbatim_body` fails if one of those
  agents gets an include, and it names the runner to change.
- The catalog finding was not adopted. The column is defined as the lines in the
  file (`_count_loc` in `build/generate_agent_catalog.py`), so a short include file
  has a low count by definition.
- The tag check accepts the spaced form, so the renderer refuses it.
- The README puts the heading in each file and names the reference page.
- `test_vscode_output_is_the_same_for_both_layouts` calls the generator without the
  Copilot source, so it proves expansion.

### Alternatives checked

- **Baseline entry on `main` first**: independent-thinker found that `compare()` in
  `scripts/validation/nl_debt_ceiling.py` fails an entry whose files do not exist
  yet as "shrank below baseline".
- **Skill instead of an agent**: no seat tested it.

### Next Steps

None. No seat blocked. Every finding above is fixed, guarded by a test, or declined
with a reason in the same pull request.
