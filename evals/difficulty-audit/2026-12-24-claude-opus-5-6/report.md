# Eval difficulty audit: claude-opus-5-6, 2026-12-24

Each case ran cold: the model alone, with an empty plugin and no repository rules.
Judge: claude-sonnet-5-5. Claude Code 2.1.358. Cost $117.44. Cases read at b64f0e80bb (2026-12-24).

## Summary

| Measure | Value |
|---|---|
| Active corpora | 93 |
| Active cases | 868 |
| First-try passes over scored cases | 392 of 868 (45.2%) |
| Cases with no score (errored or not run) | 0 |
| Cases left out (they need a scaffold) | 7 |
| Corpora above 90% | 1 |
| Cases retired | 18 |
| Cases hardened | 18 |
| Planned: retire | 0 |
| Planned: harden | 2 |

## Hardening plan

### skills/git-advanced-workflows: 3 of 3 (100.0%)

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

- `agents/qa/verdict-AP-8`
- `agents/security/verdict-S6`
- `agents/security/verdict-S8`
- `agents/silent-failure-hunter/verdict-SFH8`
- `agents/silent-failure-hunter/verdict-SFH9`
- `skills/ai-agents-debugging-playbook/H1-version-field-gate`
- `skills/ai-agents-external-claims/H1-docs-as-runtime-proof`
- `skills/ai-agents-validation-and-qa/H1-skill-test-location`
- `skills/chaos-experiment/H1-tolerance-verdict`
- `skills/chestertons-fence/H1-file-probe-for-a-line`
- `skills/context-optimizer/H1-distill-shared-log`
- `skills/domain-design/H1-three-design-axes`
- `skills/evidence-provenance/H1-three-files-one-loop`
- `skills/merge-resolver/H1-add-add-evidence-file`
- `skills/pre-mortem/H1-score-bands`
- `skills/repository-completion-proof/H1-one-zero-reading`
- `skills/repository-pr-recovery/H1-producer-identity`
- `skills/using-serena-symbols/H1-no-active-project`

## Left out cases

- `skills/build/e2e-PT-01`
- `skills/build/e2e-PT-02`
- `skills/plan/e2e-PT-03`
- `skills/plan/e2e-PT-04`
- `skills/technical-writing/released-version`
- `skills/test/e2e-PT-05`
- `skills/test/e2e-PT-06`

## First-try rate per corpus

| Corpus | Cases | Scored | First-try passes | Rate |
|---|---|---|---|---|
| `skills/git-advanced-workflows` | 3 | 3 | 3 | 100.0% |
| `agents/code-reviewer` | 9 | 9 | 8 | 88.9% |
| `agents/architect` | 8 | 8 | 7 | 87.5% |
| `agents/code-simplifier` | 8 | 8 | 7 | 87.5% |
| `agents/critic` | 8 | 8 | 7 | 87.5% |
| `skills/ai-agents-validation-and-qa` | 7 | 7 | 6 | 85.7% |
| `skills/domain-design` | 7 | 7 | 6 | 85.7% |
| `agents/security` | 13 | 13 | 11 | 84.6% |
| `skills/avoiding-manufactured-work` | 11 | 11 | 9 | 81.8% |
| `agents/implementer` | 16 | 16 | 13 | 81.2% |
| `skills/spec` | 26 | 26 | 21 | 80.8% |
| `skills/repository-completion-proof` | 5 | 5 | 4 | 80.0% |
| `skills/repository-pr-recovery` | 5 | 5 | 4 | 80.0% |
| `skills/validate-pr-description` | 5 | 5 | 4 | 80.0% |
| `agents/qa` | 9 | 9 | 7 | 77.8% |
| `agents/orchestrator` | 33 | 33 | 25 | 75.8% |
| `skills/ai-agents-debugging-playbook` | 4 | 4 | 3 | 75.0% |
| `skills/ai-agents-external-claims` | 4 | 4 | 3 | 75.0% |
| `skills/chaos-experiment` | 4 | 4 | 3 | 75.0% |
| `skills/context-optimizer` | 4 | 4 | 3 | 75.0% |
| `skills/evidence-provenance` | 4 | 4 | 3 | 75.0% |
| `skills/pre-mortem` | 4 | 4 | 3 | 75.0% |
| `skills/repository-consumer-proof` | 4 | 4 | 3 | 75.0% |
| `skills/using-serena-symbols` | 4 | 4 | 3 | 75.0% |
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
| `agents/silent-failure-hunter` | 5 | 5 | 3 | 60.0% |
| `skills/chestertons-fence` | 5 | 5 | 3 | 60.0% |
| `skills/merge-resolver` | 5 | 5 | 3 | 60.0% |
| `skills/build` | 27 | 27 | 15 | 55.6% |
| `skills/skillforge` | 22 | 22 | 12 | 54.5% |
| `skills/decision-question` | 4 | 4 | 2 | 50.0% |
| `skills/sync` | 4 | 4 | 2 | 50.0% |
| `skills/technical-writing` | 36 | 36 | 17 | 47.2% |
| `skills/ship` | 31 | 31 | 14 | 45.2% |
| `skills/adr-generator` | 9 | 9 | 4 | 44.4% |
| `skills/retrospective` | 12 | 12 | 5 | 41.7% |
| `skills/decision-critic` | 5 | 5 | 2 | 40.0% |
| `skills/memory` | 10 | 10 | 4 | 40.0% |
| `skills/plan` | 13 | 13 | 5 | 38.5% |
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
| `skills/prompt-engineer` | 3 | 3 | 1 | 33.3% |
| `skills/quality-grades` | 3 | 3 | 1 | 33.3% |
| `skills/security-review` | 3 | 3 | 1 | 33.3% |
| `skills/skill-doctor` | 30 | 30 | 10 | 33.3% |
| `skills/steering-matcher` | 3 | 3 | 1 | 33.3% |
| `skills/windows-image-updater` | 3 | 3 | 1 | 33.3% |
| `skills/pr` | 52 | 52 | 16 | 30.8% |
| `skills/review` | 59 | 59 | 16 | 27.1% |
| `skills/agent-harness-reference` | 4 | 4 | 1 | 25.0% |
| `skills/research` | 12 | 12 | 3 | 25.0% |
| `skills/skillify` | 5 | 5 | 1 | 20.0% |
| `skills/skill-bootstrap` | 42 | 42 | 8 | 19.0% |
| `skills/autoplan` | 29 | 29 | 5 | 17.2% |
| `skills/software-engineering-library` | 6 | 6 | 1 | 16.7% |
| `skills/test` | 21 | 21 | 3 | 14.3% |
| `skills/skillopt` | 23 | 23 | 2 | 8.7% |
| `skills/adr-review` | 5 | 5 | 0 | 0.0% |
| `skills/analyze` | 5 | 5 | 0 | 0.0% |
| `skills/code-qualities-assessment` | 5 | 5 | 0 | 0.0% |
| `skills/friction` | 2 | 2 | 0 | 0.0% |
| `skills/github` | 14 | 14 | 0 | 0.0% |
| `skills/llm-council` | 2 | 2 | 0 | 0.0% |
| `skills/memory-search` | 5 | 5 | 0 | 0.0% |
| `skills/observability` | 4 | 4 | 0 | 0.0% |
| `skills/orphan-ref-validator` | 14 | 14 | 0 | 0.0% |
| `skills/sol-loop` | 3 | 3 | 0 | 0.0% |
| `skills/threat-modeling` | 5 | 5 | 0 | 0.0% |
