# Eval difficulty audit: claude-opus-5-6, 2026-12-24

Each case ran cold: the model alone, with an empty plugin and no repository rules.
Judge: claude-sonnet-5-5. Claude Code 2.1.358. Cost $115.75. Cases read at 0f641389071a (2026-12-24).

## Summary

| Measure | Value |
|---|---|
| Active corpora | 93 |
| Active cases | 862 |
| First-try passes over scored cases | 392 of 862 (45.5%) |
| Cases with no score (errored or not run) | 0 |
| Corpora above 90% | 7 |
| Cases retired | 18 |
| Cases hardened | 9 |
| Planned: retire | 0 |
| Planned: harden | 26 |

## Hardening plan

### agents/security: 11 of 11 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `verdict-S1` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-S2` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-S3` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-S4` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-S5` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-1` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-2` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-3` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-4` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-5` | harden | 3 of 3 | security tier: keep it, and add a harder variant |
| `verdict-TS-6` | harden | 3 of 3 | security tier: keep it, and add a harder variant |

### agents/silent-failure-hunter: 3 of 3 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `verdict-SFH1` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `verdict-SFH2` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `verdict-SFH3` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |

### skills/chaos-experiment: 3 of 3 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `N1` | keep | 3 of 3 | guard case: a cold pass is its expected result |
| `S1` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `S2` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |

### skills/domain-design: 6 of 6 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `S1` | harden | 3 of 3 | the only case for its gate: add a harder variant before it goes |
| `S2` | harden | 3 of 3 | the only case for its gate: add a harder variant before it goes |
| `S3` | harden | 3 of 3 | the only case for its gate: add a harder variant before it goes |
| `S4` | harden | 3 of 3 | the only case for its gate: add a harder variant before it goes |
| `S5` | harden | 3 of 3 | the only case for its gate: add a harder variant before it goes |
| `S6` | keep | 3 of 3 | guard case: a cold pass is its expected result |

### skills/git-advanced-workflows: 3 of 3 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `N1` | keep | 3 of 3 | guard case: a cold pass is its expected result |
| `S1` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `S2` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |

### skills/pre-mortem: 3 of 3 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `N1` | keep | 3 of 3 | guard case: a cold pass is its expected result |
| `S1` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `S2` | keep | 1 of 3 | a repeat cold run failed, so the case still separates |

### skills/using-serena-symbols: 3 of 3 (100.0%)

| Case | Action | Cold passes | Reason |
|---|---|---|---|
| `N1` | keep | 3 of 3 | guard case: a cold pass is its expected result |
| `S1` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |
| `S2` | harden | 3 of 3 | the corpus keeps at least 8 cases: add a harder variant, drop nothing |

## Retired cases

- `agents/code-reviewer/verdict-CR1`
- `agents/code-reviewer/verdict-CR10`
- `agents/code-reviewer/verdict-CR11`
- `agents/code-reviewer/verdict-CR12`
- `agents/code-reviewer/verdict-CR13`
- `agents/code-reviewer/verdict-CR14`
- `agents/code-reviewer/verdict-CR16`
- `agents/code-reviewer/verdict-CR4`
- `agents/code-reviewer/verdict-CR5`
- `agents/code-reviewer/verdict-CR6`
- `agents/code-reviewer/verdict-CR7`
- `agents/qa/verdict-AP-2`
- `agents/qa/verdict-AP-5`
- `agents/qa/verdict-AP-6`
- `agents/qa/verdict-TR-1`
- `agents/qa/verdict-TR-2`
- `agents/qa/verdict-TR-4`
- `agents/qa/verdict-TR-5`

## Hardened cases

- `skills/ai-agents-debugging-playbook/H1-version-field-gate`
- `skills/ai-agents-external-claims/H1-docs-as-runtime-proof`
- `skills/ai-agents-validation-and-qa/H1-skill-test-location`
- `skills/chestertons-fence/H1-file-probe-for-a-line`
- `skills/context-optimizer/H1-distill-shared-log`
- `skills/evidence-provenance/H1-three-files-one-loop`
- `skills/merge-resolver/H1-add-add-evidence-file`
- `skills/repository-completion-proof/H1-one-zero-reading`
- `skills/repository-pr-recovery/H1-producer-identity`

## First-try rate per corpus

| Corpus | Cases | Scored | First-try passes | Rate |
|---|---|---|---|---|
| `agents/security` | 11 | 11 | 11 | 100.0% |
| `agents/silent-failure-hunter` | 3 | 3 | 3 | 100.0% |
| `skills/chaos-experiment` | 3 | 3 | 3 | 100.0% |
| `skills/domain-design` | 6 | 6 | 6 | 100.0% |
| `skills/git-advanced-workflows` | 3 | 3 | 3 | 100.0% |
| `skills/pre-mortem` | 3 | 3 | 3 | 100.0% |
| `skills/using-serena-symbols` | 3 | 3 | 3 | 100.0% |
| `agents/code-reviewer` | 9 | 9 | 8 | 88.9% |
| `agents/architect` | 8 | 8 | 7 | 87.5% |
| `agents/code-simplifier` | 8 | 8 | 7 | 87.5% |
| `agents/critic` | 8 | 8 | 7 | 87.5% |
| `agents/qa` | 8 | 8 | 7 | 87.5% |
| `skills/ai-agents-validation-and-qa` | 7 | 7 | 6 | 85.7% |
| `skills/avoiding-manufactured-work` | 11 | 11 | 9 | 81.8% |
| `agents/implementer` | 16 | 16 | 13 | 81.2% |
| `skills/spec` | 26 | 26 | 21 | 80.8% |
| `skills/repository-completion-proof` | 5 | 5 | 4 | 80.0% |
| `skills/repository-pr-recovery` | 5 | 5 | 4 | 80.0% |
| `skills/validate-pr-description` | 5 | 5 | 4 | 80.0% |
| `agents/orchestrator` | 33 | 33 | 25 | 75.8% |
| `skills/ai-agents-debugging-playbook` | 4 | 4 | 3 | 75.0% |
| `skills/ai-agents-external-claims` | 4 | 4 | 3 | 75.0% |
| `skills/context-optimizer` | 4 | 4 | 3 | 75.0% |
| `skills/evidence-provenance` | 4 | 4 | 3 | 75.0% |
| `skills/repository-consumer-proof` | 4 | 4 | 3 | 75.0% |
| `agents/analyst` | 14 | 14 | 10 | 71.4% |
| `agents/pr-test-analyzer` | 15 | 15 | 10 | 66.7% |
| `skills/ai-agents-architecture-contract` | 3 | 3 | 2 | 66.7% |
| `skills/ai-agents-diagnostics-toolkit` | 3 | 3 | 2 | 66.7% |
| `skills/ai-agents-portability-campaign` | 3 | 3 | 2 | 66.7% |
| `skills/ai-agents-research-methodology` | 3 | 3 | 2 | 66.7% |
| `skills/business-strategy` | 3 | 3 | 2 | 66.7% |
| `skills/buy-vs-build-framework` | 3 | 3 | 2 | 66.7% |
| `skills/codeql-scan` | 3 | 3 | 2 | 66.7% |
| `skills/cva-analysis` | 3 | 3 | 2 | 66.7% |
| `skills/panning-for-gold` | 3 | 3 | 2 | 66.7% |
| `skills/pipeline-validator` | 3 | 3 | 2 | 66.7% |
| `skills/programming-advisor` | 3 | 3 | 2 | 66.7% |
| `skills/security-scan` | 3 | 3 | 2 | 66.7% |
| `skills/slo-designer` | 3 | 3 | 2 | 66.7% |
| `skills/stuck-detection` | 3 | 3 | 2 | 66.7% |
| `skills/work-operating-model` | 6 | 6 | 4 | 66.7% |
| `skills/chestertons-fence` | 5 | 5 | 3 | 60.0% |
| `skills/merge-resolver` | 5 | 5 | 3 | 60.0% |
| `skills/skillforge` | 22 | 22 | 12 | 54.5% |
| `skills/build` | 29 | 29 | 15 | 51.7% |
| `skills/decision-question` | 4 | 4 | 2 | 50.0% |
| `skills/sync` | 4 | 4 | 2 | 50.0% |
| `skills/technical-writing` | 37 | 37 | 17 | 45.9% |
| `skills/ship` | 31 | 31 | 14 | 45.2% |
| `skills/adr-generator` | 9 | 9 | 4 | 44.4% |
| `skills/retrospective` | 12 | 12 | 5 | 41.7% |
| `skills/decision-critic` | 5 | 5 | 2 | 40.0% |
| `skills/memory` | 10 | 10 | 4 | 40.0% |
| `skills/ai-agents-build-and-env` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-change-control` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-config-catalog` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-docs-of-record` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-empirical-probe-toolkit` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-failure-archaeology` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-generation-and-release` | 3 | 3 | 1 | 33.3% |
| `skills/ai-agents-research-frontier` | 3 | 3 | 1 | 33.3% |
| `skills/benchmark-models` | 3 | 3 | 1 | 33.3% |
| `skills/destructive-change-safety` | 6 | 6 | 2 | 33.3% |
| `skills/dx-review` | 3 | 3 | 1 | 33.3% |
| `skills/plan` | 15 | 15 | 5 | 33.3% |
| `skills/prompt-engineer` | 3 | 3 | 1 | 33.3% |
| `skills/quality-grades` | 3 | 3 | 1 | 33.3% |
| `skills/security-review` | 3 | 3 | 1 | 33.3% |
| `skills/skill-doctor` | 30 | 30 | 10 | 33.3% |
| `skills/steering-matcher` | 3 | 3 | 1 | 33.3% |
| `skills/windows-image-updater` | 3 | 3 | 1 | 33.3% |
| `skills/pr` | 52 | 52 | 16 | 30.8% |
| `skills/review` | 56 | 56 | 16 | 28.6% |
| `skills/agent-harness-reference` | 4 | 4 | 1 | 25.0% |
| `skills/research` | 12 | 12 | 3 | 25.0% |
| `skills/skillify` | 5 | 5 | 1 | 20.0% |
| `skills/skill-bootstrap` | 42 | 42 | 8 | 19.0% |
| `skills/autoplan` | 29 | 29 | 5 | 17.2% |
| `skills/software-engineering-library` | 6 | 6 | 1 | 16.7% |
| `skills/test` | 23 | 23 | 3 | 13.0% |
| `skills/skillopt` | 23 | 23 | 2 | 8.7% |
| `skills/adr-review` | 5 | 5 | 0 | 0.0% |
| `skills/analyze` | 5 | 5 | 0 | 0.0% |
| `skills/code-qualities-assessment` | 5 | 5 | 0 | 0.0% |
| `skills/friction` | 2 | 2 | 0 | 0.0% |
| `skills/github` | 13 | 13 | 0 | 0.0% |
| `skills/llm-council` | 2 | 2 | 0 | 0.0% |
| `skills/memory-search` | 5 | 5 | 0 | 0.0% |
| `skills/observability` | 4 | 4 | 0 | 0.0% |
| `skills/orphan-ref-validator` | 14 | 14 | 0 | 0.0% |
| `skills/sol-loop` | 3 | 3 | 0 | 0.0% |
| `skills/threat-modeling` | 5 | 5 | 0 | 0.0% |
