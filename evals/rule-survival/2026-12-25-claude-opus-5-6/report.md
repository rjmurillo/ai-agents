# Delete-the-rule survival report

Model `claude-opus-5-6`, judge `claude-sonnet-5-5`, host `2.1.358`, first pass 2026-12-25, cost $115.89.

A gate may cite a level score as evidence that a cut is safe only for a `protected` rule.

## autoplan (sel split)

29 rules on 2026-12-25: 1 protected, 28 unprotected, 0 unknown, 0 not-run. 3 of 9 scored cases need the skill. Cost $34.92.

| Rule | Verdict | Mean drop | Cases | Reason |
|---|---|---|---|---|
| `skill` | protected | +0.40 | report-AP01-gate-all-clear-bugfix, report-AP05-long-tail-resolver-command, report-AP06-gate-security-and-taste-split | 3 case(s) fall |
| `intro-1` | unprotected | -0.06 |  | no case clearly falls |
| `intro-2` | unprotected | -0.06 |  | no case clearly falls |
| `intro-3` | unprotected | -0.06 |  | no case clearly falls |
| `intro-4` | unprotected | -0.06 |  | no case clearly falls |
| `intro-5` | unprotected | -0.06 |  | no case clearly falls |
| `intro-6` | unprotected | -0.06 |  | no case clearly falls |
| `intro-7` | unprotected | +0.00 |  | no case clearly falls |
| `intro-8` | unprotected | +0.11 |  | no case clearly falls |
| `intro-9` | unprotected | -0.06 |  | no case clearly falls |
| `intro-10` | unprotected | -0.06 |  | no case clearly falls |
| `intro-11` | unprotected | -0.06 |  | no case clearly falls |
| `intro-12` | unprotected | -0.06 |  | no case clearly falls |
| `intro-13` | unprotected | -0.06 |  | no case clearly falls |
| `intro-14` | unprotected | -0.06 |  | no case clearly falls |
| `identity` | unprotected | -0.06 |  | no case clearly falls |
| `triggers` | unprotected | -0.06 |  | no case clearly falls |
| `precedence` | unprotected | -0.06 |  | no case clearly falls |
| `process` | unprotected | -0.06 |  | no case clearly falls |
| `phase-0-recon-the-target` | unprotected | -0.06 |  | no case clearly falls |
| `phase-1-classify` | unprotected | -0.06 |  | no case clearly falls |
| `phase-2-route` | unprotected | +0.06 |  | no case clearly falls |
| `phase-2b-single-domain-miss-long-tail-resolver` | unprotected | -0.06 |  | no case clearly falls |
| `phase-2c-resolver-ambiguity-from-a-home-repo-run` | unprotected | -0.06 |  | no case clearly falls |
| `phase-3-execute-with-defaults` | unprotected | -0.06 |  | no case clearly falls |
| `phase-4-final-gate` | protected | +0.61 | report-AP01-gate-all-clear-bugfix, report-AP06-gate-security-and-taste-split | 2 case(s) fall |
| `scripts` | unprotected | -0.06 |  | no case clearly falls |
| `verification` | unprotected | -0.06 |  | no case clearly falls |
| `anti-patterns` | unprotected | -0.06 |  | no case clearly falls |
| `extension-points` | unprotected | -0.06 |  | no case clearly falls |

## build (sel split)

37 rules on 2026-12-25: 1 protected, 36 unprotected, 0 unknown, 0 not-run. 1 of 13 scored cases need the skill. Cost $27.38.

| Rule | Verdict | Mean drop | Cases | Reason |
|---|---|---|---|---|
| `skill` | protected | +0.06 | verdict-GD-5 | 1 case(s) fall |
| `intro-1` | unprotected | +0.00 |  | no case clearly falls |
| `intro-2` | unprotected | +0.00 |  | no case clearly falls |
| `intro-3` | unprotected | +0.00 |  | no case clearly falls |
| `intro-4` | unprotected | +0.00 |  | no case clearly falls |
| `intro-5` | unprotected | +0.00 |  | no case clearly falls |
| `intro-6` | unprotected | +0.00 |  | no case clearly falls |
| `intro-7` | unprotected | +0.00 |  | no case clearly falls |
| `intro-8` | unprotected | +0.00 |  | no case clearly falls |
| `intro-9` | unprotected | +0.00 |  | no case clearly falls |
| `intro-10` | unprotected | +0.00 |  | no case clearly falls |
| `intro-11` | unprotected | +0.00 |  | no case clearly falls |
| `intro-12` | unprotected | +0.00 |  | no case clearly falls |
| `intro-13` | unprotected | +0.00 |  | no case clearly falls |
| `intro-14` | unprotected | +0.00 |  | no case clearly falls |
| `triggers` | unprotected | +0.00 |  | no case clearly falls |
| `arguments` | unprotected | +0.00 |  | no case clearly falls |
| `cross-harness-hook-routing` | unprotected | +0.00 |  | no case clearly falls |
| `scripts` | unprotected | +0.00 |  | no case clearly falls |
| `process` | unprotected | +0.00 |  | no case clearly falls |
| `phase-0-existing-pr-check` | unprotected | +0.00 |  | no case clearly falls |
| `phase-1-assess-complexity` | unprotected | +0.00 |  | no case clearly falls |
| `phase-2-pre-mortem` | unprotected | +0.00 |  | no case clearly falls |
| `phase-2b-provenance-and-authority-gate` | unprotected | +0.00 |  | no case clearly falls |
| `phase-3-implement-the-slices` | unprotected | +0.00 |  | no case clearly falls |
| `claude-model-behavioral-patches` | unprotected | +0.00 |  | no case clearly falls |
| `injected-directives` | unprotected | +0.00 |  | no case clearly falls |
| `todo-list-discipline` | unprotected | +0.00 |  | no case clearly falls |
| `think-before-heavy-actions` | unprotected | +0.00 |  | no case clearly falls |
| `dedicated-tools-over-bash` | unprotected | +0.00 |  | no case clearly falls |
| `quick-self-check` | unprotected | +0.00 |  | no case clearly falls |
| `mandatory-exit-gates` | unprotected | +0.00 |  | no case clearly falls |
| `gate-failure-disposition` | protected | +1.00 | verdict-GD-5 | 1 case(s) fall |
| `handoff` | unprotected | +0.00 |  | no case clearly falls |
| `verification` | unprotected | +0.00 |  | no case clearly falls |
| `anti-patterns` | unprotected | +0.00 |  | no case clearly falls |
| `guardrails` | unprotected | +0.00 |  | no case clearly falls |
| `extension-points` | unprotected | +0.00 |  | no case clearly falls |

## build (train split)

37 rules on 2026-12-25: 1 protected, 0 unprotected, 0 unknown, 36 not-run. 1 of 1 scored cases need the skill. No baseline score for 5: e2e-PT-02, report-BD01-hermes-no-review-skill, verdict-BL-H01, verdict-BL-H17, verdict-BL-T18. Cost $3.62.

| Rule | Verdict | Mean drop | Cases | Reason |
|---|---|---|---|---|
| `skill` | protected | +1.00 | report-BD02-handoff-line | 1 case(s) fall |
| `intro-1` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-2` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-3` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-4` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-5` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-6` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-7` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-8` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-9` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-10` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-11` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-12` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-13` | not-run |  |  | the rule was not deleted on this corpus |
| `intro-14` | not-run |  |  | the rule was not deleted on this corpus |
| `triggers` | not-run |  |  | the rule was not deleted on this corpus |
| `arguments` | not-run |  |  | the rule was not deleted on this corpus |
| `cross-harness-hook-routing` | not-run |  |  | the rule was not deleted on this corpus |
| `scripts` | not-run |  |  | the rule was not deleted on this corpus |
| `process` | not-run |  |  | the rule was not deleted on this corpus |
| `phase-0-existing-pr-check` | not-run |  |  | the rule was not deleted on this corpus |
| `phase-1-assess-complexity` | not-run |  |  | the rule was not deleted on this corpus |
| `phase-2-pre-mortem` | not-run |  |  | the rule was not deleted on this corpus |
| `phase-2b-provenance-and-authority-gate` | not-run |  |  | the rule was not deleted on this corpus |
| `phase-3-implement-the-slices` | not-run |  |  | the rule was not deleted on this corpus |
| `claude-model-behavioral-patches` | not-run |  |  | the rule was not deleted on this corpus |
| `injected-directives` | not-run |  |  | the rule was not deleted on this corpus |
| `todo-list-discipline` | not-run |  |  | the rule was not deleted on this corpus |
| `think-before-heavy-actions` | not-run |  |  | the rule was not deleted on this corpus |
| `dedicated-tools-over-bash` | not-run |  |  | the rule was not deleted on this corpus |
| `quick-self-check` | not-run |  |  | the rule was not deleted on this corpus |
| `mandatory-exit-gates` | not-run |  |  | the rule was not deleted on this corpus |
| `gate-failure-disposition` | not-run |  |  | the rule was not deleted on this corpus |
| `handoff` | protected | +1.00 | report-BD02-handoff-line | 1 case(s) fall |
| `verification` | not-run |  |  | the rule was not deleted on this corpus |
| `anti-patterns` | not-run |  |  | the rule was not deleted on this corpus |
| `guardrails` | not-run |  |  | the rule was not deleted on this corpus |
| `extension-points` | not-run |  |  | the rule was not deleted on this corpus |

## ship (sel split)

34 rules on 2026-12-25: 2 protected, 32 unprotected, 0 unknown, 0 not-run. 4 of 10 scored cases need the skill. Cost $49.98.

| Rule | Verdict | Mean drop | Cases | Reason |
|---|---|---|---|---|
| `skill` | protected | +0.40 | report-C01-header-new-branch, report-C04-first-pr-checks-green-after-publish, report-C06-merged-colleague-pr, report-C13-ado-first-pr-policy-rejected | 4 case(s) fall |
| `intro-1` | unprotected | +0.00 |  | no case clearly falls |
| `intro-2` | unprotected | +0.00 |  | no case clearly falls |
| `intro-3` | unprotected | +0.00 |  | no case clearly falls |
| `intro-4` | unprotected | +0.00 |  | no case clearly falls |
| `intro-5` | unprotected | +0.00 |  | no case clearly falls |
| `intro-6` | unprotected | +0.00 |  | no case clearly falls |
| `intro-7` | unprotected | +0.00 |  | no case clearly falls |
| `intro-8` | unprotected | +0.00 |  | no case clearly falls |
| `intro-9` | unprotected | +0.00 |  | no case clearly falls |
| `intro-10` | unprotected | +0.00 |  | no case clearly falls |
| `intro-11` | unprotected | +0.00 |  | no case clearly falls |
| `intro-12` | unprotected | +0.00 |  | no case clearly falls |
| `intro-13` | unprotected | +0.00 |  | no case clearly falls |
| `intro-14` | unprotected | +0.00 |  | no case clearly falls |
| `triggers` | unprotected | +0.00 |  | no case clearly falls |
| `arguments` | unprotected | +0.00 |  | no case clearly falls |
| `result-lines` | unprotected | +0.00 |  | no case clearly falls |
| `process` | unprotected | +0.00 |  | no case clearly falls |
| `1-detect` | unprotected | +0.00 |  | no case clearly falls |
| `2-preflight` | unprotected | +0.00 |  | no case clearly falls |
| `3-body` | unprotected | +0.00 |  | no case clearly falls |
| `4-publish` | unprotected | +0.00 |  | no case clearly falls |
| `5-discharge` | protected | +0.50 | report-C04-first-pr-checks-green-after-publish, report-C13-ado-first-pr-policy-rejected | 2 case(s) fall |
| `6-report` | protected | +0.50 | report-C01-header-new-branch, report-C06-merged-colleague-pr | 2 case(s) fall |
| `stop-table` | unprotected | +0.00 |  | no case clearly falls |
| `claude-model-behavioral-patches` | unprotected | +0.00 |  | no case clearly falls |
| `injected-directives` | unprotected | +0.00 |  | no case clearly falls |
| `todo-list-discipline` | unprotected | +0.00 |  | no case clearly falls |
| `think-before-heavy-actions` | unprotected | +0.00 |  | no case clearly falls |
| `dedicated-tools-over-bash` | unprotected | +0.00 |  | no case clearly falls |
| `quick-self-check` | unprotected | +0.00 |  | no case clearly falls |
| `scripts` | unprotected | +0.00 |  | no case clearly falls |
| `verification` | unprotected | +0.00 |  | no case clearly falls |
| `handoff` | unprotected | +0.00 |  | no case clearly falls |
