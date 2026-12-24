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

## 2026-12-23 amendment: constant raw SQL

`findings_are_advisory`, named above, is now `findings_are_nonblocking`.

| Claim | Kind | Source checked | Result |
|---|---|---|---|
| The raw-query rule reports at `ERROR` and does not check for SQLAlchemy or runtime input. | Behavior | Read the rule from `https://semgrep.dev/c/r/python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query`. Its patterns name only `$CONNECTION.execute` and SQL built with `+`, `%`, `.format`, or an f-string. | VERIFIED |
| `formatted-sql-query` reports at `WARNING`. | Behavior | Scanned eight fixtures with Semgrep 1.189.0 and `--config auto`. Every hit from that rule carried `WARNING`. | VERIFIED |
| Excluding the rule by import unblocks 20 injection and unproved cases. | Behavior | Paired eval on `48972f1caf` (2026-12-23), 16/36. Each miss named an unsafe case that exited 0. | VERIFIED |
| The base scores 23/36 and the candidate 36/36. | Behavior | Paired eval on `ae0544be0624a477d0f5f0d5f130239ee91554cb` and `48972f1caf33a67893c2bd8af8bb703cd80cf7e8` (2026-12-23). The cases are listed below. | VERIFIED |
| Every listed dynamic binder keeps a named constant unproved, also in an in-place update or a match pattern. A lone carriage return, an encoding other than UTF-8, and an unparseable file each keep the finding blocking. | Contract | `tests/validation/test_semgrep_constant_sql.py`, 121 tests at `48972f1caf` (2026-12-23), 100% line and branch coverage of the proof module. | VERIFIED |
| Both pushes in issue #7876 have the stated shapes. | History | Read `bbd2d4b90b^` (2026-11-27 issue report) for push 1 and `06a551c786^` for push 2. Push 1 uses module constants. Push 2 uses the `columns` parameter. | VERIFIED |

Eval cases. `pr7870_push1` and `pr7870_push2_parameter` are the two files that
issue #7876 reports. The other cases are short files. The
eval script is not in the repository, and
`tests/validation/test_semgrep_constant_sql.py` holds the same shapes.

- Must pass: `const_fstring`, `const_concat`, `const_percent`, `const_format`,
  `const_local_var`, `const_with_bound_params`, `const_multiline`,
  `pr7870_push1`, `literal_control`, `const_reused_name`, `const_loop`,
  `const_ternary`, `const_join`, `const_like_param`,
  `const_param_call`.
- Must block: `inj_fstring`, `inj_concat`, `inj_percent`, `inj_format`,
  `inj_local_var`, `inj_shadowed_constant`, `inj_rebound_constant`,
  `inj_beside_constant`, `pr7870_push2_parameter`, `inj_reused_name`,
  `inj_locals_update`, `inj_loop`, `inj_ternary`, `inj_join_list`,
  `inj_star_import`, `inj_call_result`, `inj_second_argument`,
  `inj_wrapped_second_argument`,
  `inj_imported_execute`, `inj_globals_update`, `inj_sqlalchemy`.
