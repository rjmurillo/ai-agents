# ADR-054 severity amendment claims ledger

| Claim | Kind | Source checked | Result |
|---|---|---|---|
| The native `ERROR` selector drops `HIGH` and `CRITICAL`. | Behavior | Paired local fixture on base `d372dcc2dddc4ffe2458df0b864f71d94f381831` with real scanners 1.171.0 and 1.189.0. The unfiltered controls reported each named severity. Both base runs let HIGH and CRITICAL pass. | VERIFIED |
| The hook scans without a severity selector and requests Semgrep's finding exit. | Contract | Read `_semgrep_command` in `scripts/validation/git_hook_policy.py`. It passes `--error` and `--json`. | VERIFIED |
| Coverage and error checks precede any advisory downgrade. Unknown results retain the finding exit. | Contract | Read `_verify_semgrep_targets` in `scripts/validation/git_hook_policy.py` and `findings_are_advisory` in `scripts/validation/semgrep_findings.py`. The downgrade requires a nonempty results list and every finding to have a recognized advisory severity. | VERIFIED |
| The advisory check allows warning and informational findings while blocking ERROR, HIGH, and CRITICAL. | Behavior | Paired fixture on the candidate with 1.189.0 scored 6/6. The base scored 4/6. | VERIFIED |
| Issue #7723 tracks this behavior. | Issue | Read the title and expected fix on [issue #7723](https://github.com/rjmurillo/ai-agents/issues/7723). | VERIFIED |
| The sampled registry carried no HIGH or CRITICAL rules. | Count | Counted 1,074 rules in the December 20, 2026 response from `https://semgrep.dev/c/auto`, SHA-256 `3be23ae776ff19410f26d1da6e3d6b765014238f45897f1e784f5886609738b6`. The counts were 310 ERROR, 722 WARNING, 11 MEDIUM, and 31 INFO. | VERIFIED |
| The live rules run exercised the pinned scanner. | Behavior | Semgrep 1.189.0 scanned `scripts/validation/git_hook_policy.py` with `--config auto` and no exclusion flags. It reported two ERROR findings, both from the Python 3.6 compatibility family already excluded by the production hook. The production hook scan of three candidate Python files reported zero findings and zero errors. | VERIFIED |
