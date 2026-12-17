# Hermes restore: anti-slop rule shares for the review, ship, and security-scan scripts

Measured on 2026-12-15 at `3fc0a402db` (branch `feat/w6-hermes-review-ship`) against the merge base `2638cc2d8e` (2026-12-15).

## Why this table exists

The branch adds the `review`, `ship`, and `security-scan` skills to the Hermes `delivery` pack. The build writes 33 Python files to `src/hermes/project-toolkit-delivery/skills/`. Each file is a sixth copy of a script that five host trees (`src/claude`, `src/codex`, `src/copilot-cli`, `src/cursor`, `src/muse`) already hold.

`scripts/ci/anti_slop_ratchet.py --base-ref origin/main` blocks a pull request when a rule count is above the count at the merge base. On 2026-12-15 at `3fc0a402db` it reports 117 rules above the base, with a total growth of 1058 findings.

A fix in a source script under `src/claude/skills/<skill>/scripts/` leaves all six copies after a rebuild. For a rule with growth `g`, the count after a cut of `x` findings in the source is `base + g - 6x`. The rule passes when `x >= ceil(g / 6)`.

## How to measure

```text
uv run --frozen --extra dev python scripts/ci/anti_slop_ratchet.py --base-ref origin/main
uv run --frozen --extra dev python scripts/ci/anti_slop_ratchet.py --report
```

The first command is the gate. The second prints the count of each rule for the current tree. The growth column below is the count at `3fc0a402db` minus the count at `2638cc2d8e`. The three skill columns are the counts in one copy of that skill's scripts, measured with the scanner's Ruff flags and ast-grep rule set on `src/claude/skills/<skill>/scripts/`.

## Table (2026-12-15, `3fc0a402db` against `2638cc2d8e`)

| Rule | Base | Head | Growth | review | ship | security-scan | Cut needed |
|---|---:|---:|---:|---:|---:|---:|---:|
| `py:ruff:DOC201` | 29506 | 29827 | 321 | 194 | 82 | 45 | 54 |
| `py:scb:verbose-or-return` | 1573 | 1619 | 46 | 41 | 2 | 3 | 8 |
| `py:ruff:TRY003` | 12535 | 12579 | 44 | 34 | 7 | 3 | 8 |
| `py:ruff:EM102` | 9228 | 9260 | 32 | 25 | 5 | 2 | 6 |
| `py:scb:generic-with-any` | 13063 | 13092 | 29 | 18 | 9 | 2 | 5 |
| `py:ruff:PLR2004` | 10492 | 10519 | 27 | 13 | 8 | 6 | 5 |
| `py:ruff:PLR6201` | 1439 | 1463 | 24 | 12 | 9 | 2 | 4 |
| `py:scb:consecutive-append-calls` | 1283 | 1305 | 22 | 0 | 1 | 21 | 4 |
| `py:scb:go-style-err-tuple-return` | 1193 | 1213 | 20 | 20 | 0 | 0 | 4 |
| `py:ruff:TC003` | 2348 | 2367 | 19 | 8 | 11 | 0 | 4 |
| `py:scb:redundant-return-none` | 1431 | 1450 | 19 | 10 | 7 | 2 | 4 |
| `py:ruff:FBT001` | 2199 | 2217 | 18 | 8 | 10 | 0 | 3 |
| `py:scb:dataclass-count-explosion` | 1995 | 2012 | 17 | 9 | 5 | 3 | 3 |
| `py:ruff:DOC501` | 4661 | 4676 | 15 | 10 | 3 | 2 | 3 |
| `py:ruff:S603` | 3099 | 3114 | 15 | 13 | 1 | 1 | 3 |
| `py:ruff:EXE001` | 1891 | 1905 | 14 | 9 | 4 | 1 | 3 |
| `py:ruff:S607` | 2660 | 2674 | 14 | 14 | 0 | 0 | 3 |
| `py:ruff:EM101` | 3635 | 3647 | 12 | 9 | 2 | 1 | 2 |
| `py:ruff:PLR0911` | 783 | 795 | 12 | 4 | 7 | 1 | 2 |
| `py:scb:object-type-annotation` | 5795 | 5807 | 12 | 2 | 10 | 0 | 2 |
| `py:scb:pragma-no-cover-defensive` | 282 | 294 | 12 | 0 | 12 | 0 | 2 |
| `py:scb:verbose-and-return` | 899 | 911 | 12 | 9 | 2 | 1 | 2 |
| `py:ruff:S404` | 2275 | 2286 | 11 | 8 | 2 | 1 | 2 |
| `py:scb:consecutive-if-same-variable` | 1137 | 1148 | 11 | 8 | 1 | 2 | 2 |
| `py:scb:ternary-none-comparison` | 796 | 806 | 10 | 3 | 6 | 1 | 2 |
| `py:scb:verbose-list-append-loop` | 1692 | 1702 | 10 | 3 | 0 | 7 | 2 |
| `py:scb:verbose-dict-update` | 701 | 710 | 9 | 6 | 0 | 3 | 2 |
| `py:ruff:PTH118` | 519 | 527 | 8 | 6 | 1 | 1 | 2 |
| `py:ruff:PTH123` | 410 | 418 | 8 | 4 | 0 | 4 | 2 |
| `py:ruff:ERA001` | 469 | 476 | 7 | 7 | 0 | 0 | 2 |
| `py:ruff:FBT002` | 760 | 767 | 7 | 4 | 3 | 0 | 2 |
| `py:ruff:INP001` | 2187 | 2194 | 7 | 2 | 0 | 5 | 2 |
| `py:ruff:RUF100` | 1567 | 1574 | 7 | 7 | 0 | 0 | 2 |
| `py:scb:defensive-isinstance-return` | 1314 | 1321 | 7 | 1 | 6 | 0 | 2 |
| `py:ruff:PLC2701` | 4941 | 4947 | 6 | 6 | 0 | 0 | 1 |
| `py:ruff:PLW0717` | 652 | 658 | 6 | 2 | 3 | 1 | 1 |
| `py:scb:defensive-validator-returnmix` | 1144 | 1150 | 6 | 1 | 5 | 0 | 1 |
| `py:scb:is-true-false-strict` | 6132 | 6138 | 6 | 0 | 6 | 0 | 1 |
| `py:scb:multi-none-or-chain` | 390 | 396 | 6 | 2 | 4 | 0 | 1 |
| `py:ruff:FURB105` | 172 | 177 | 5 | 5 | 0 | 0 | 1 |
| `py:ruff:FURB113` | 490 | 495 | 5 | 0 | 1 | 4 | 1 |
| `py:ruff:PLR0913` | 1311 | 1316 | 5 | 2 | 3 | 0 | 1 |
| `py:ruff:PLR0917` | 895 | 900 | 5 | 2 | 3 | 0 | 1 |
| `py:ruff:PTH113` | 229 | 234 | 5 | 4 | 1 | 0 | 1 |
| `py:scb:defensive-fstring-raise-heavy` | 1035 | 1040 | 5 | 5 | 0 | 0 | 1 |
| `py:scb:dict-get-zero-default` | 1147 | 1152 | 5 | 2 | 0 | 3 | 1 |
| `py:scb:manual-dict-counter-if-else` | 271 | 276 | 5 | 2 | 0 | 3 | 1 |
| `py:ruff:ANN401` | 4401 | 4405 | 4 | 2 | 2 | 0 | 1 |
| `py:ruff:PLW1510` | 796 | 800 | 4 | 4 | 0 | 0 | 1 |
| `py:ruff:PTH117` | 45 | 49 | 4 | 3 | 1 | 0 | 1 |
| `py:ruff:S101` | 94392 | 94396 | 4 | 3 | 1 | 0 | 1 |
| `py:scb:chained-none-check` | 199 | 203 | 4 | 2 | 0 | 2 | 1 |
| `py:scb:repeated-if-continue` | 600 | 604 | 4 | 4 | 0 | 0 | 1 |
| `py:scb:repeated-if-return-error` | 123 | 127 | 4 | 4 | 0 | 0 | 1 |
| `py:ruff:DOC502` | 119 | 122 | 3 | 3 | 0 | 0 | 1 |
| `py:ruff:FURB103` | 33 | 36 | 3 | 1 | 0 | 2 | 1 |
| `py:ruff:FURB188` | 93 | 96 | 3 | 2 | 1 | 0 | 1 |
| `py:ruff:PLC0415` | 2050 | 2053 | 3 | 3 | 0 | 0 | 1 |
| `py:ruff:PTH112` | 302 | 305 | 3 | 3 | 0 | 0 | 1 |
| `py:ruff:SIM103` | 49 | 52 | 3 | 3 | 0 | 0 | 1 |
| `py:ruff:TC006` | 357 | 360 | 3 | 1 | 0 | 2 | 1 |
| `py:scb:defensive-if-return-same` | 208 | 211 | 3 | 1 | 0 | 2 | 1 |
| `py:scb:empty-exception-subclass` | 824 | 827 | 3 | 1 | 1 | 1 | 1 |
| `py:scb:guard-return-none` | 102 | 105 | 3 | 1 | 2 | 0 | 1 |
| `py:scb:if-none-raise` | 467 | 470 | 3 | 1 | 2 | 0 | 1 |
| `py:scb:long-tuple-unpacking` | 130 | 133 | 3 | 0 | 2 | 1 | 1 |
| `py:scb:none-continue-in-loop` | 298 | 301 | 3 | 2 | 1 | 0 | 1 |
| `py:scb:return-none-guard-ladder` | 257 | 260 | 3 | 2 | 1 | 0 | 1 |
| `py:ruff:ISC004` | 1008 | 1010 | 2 | 0 | 2 | 0 | 1 |
| `py:ruff:PLC1901` | 881 | 883 | 2 | 2 | 0 | 0 | 1 |
| `py:ruff:PLR0914` | 500 | 502 | 2 | 1 | 1 | 0 | 1 |
| `py:ruff:PTH109` | 89 | 91 | 2 | 2 | 0 | 0 | 1 |
| `py:ruff:RUF059` | 150 | 152 | 2 | 2 | 0 | 0 | 1 |
| `py:scb:defensive-function-isinstance-heavy` | 438 | 440 | 2 | 0 | 2 | 0 | 1 |
| `py:scb:defensive-function-nullable-heavy` | 100 | 102 | 2 | 0 | 2 | 0 | 1 |
| `py:scb:dict-comprehension-from-keys` | 118 | 120 | 2 | 2 | 0 | 0 | 1 |
| `py:scb:isinstance-bool-exclusion` | 876 | 878 | 2 | 0 | 2 | 0 | 1 |
| `py:scb:slice-assign-listcomp-self` | 20 | 22 | 2 | 1 | 0 | 1 | 1 |
| `py:scb:verbose-none-default` | 433 | 435 | 2 | 1 | 1 | 0 | 1 |
| `py:ruff:ARG001` | 1946 | 1947 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:BLE001` | 392 | 393 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:C901` | 798 | 799 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:DOC402` | 289 | 290 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:FURB156` | 18 | 19 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:FURB171` | 15 | 16 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:PERF401` | 586 | 587 | 1 | 0 | 0 | 1 | 1 |
| `py:ruff:PIE810` | 59 | 60 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:PLR6104` | 72 | 73 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:PLR6301` | 24179 | 24180 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:PTH115` | 39 | 40 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:PTH120` | 1238 | 1239 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:PTH201` | 45 | 46 | 1 | 0 | 0 | 1 | 1 |
| `py:ruff:PYI034` | 38 | 39 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:RUF022` | 106 | 107 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:RUF023` | 6 | 7 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:RUF039` | 49 | 50 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:S105` | 181 | 182 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:SIM110` | 16 | 17 | 1 | 1 | 0 | 0 | 1 |
| `py:ruff:TRY300` | 180 | 181 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:UP017` | 414 | 415 | 1 | 0 | 1 | 0 | 1 |
| `py:ruff:UP052` | 67 | 68 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:conditional-same-target-append` | 179 | 180 | 1 | 0 | 0 | 1 | 1 |
| `py:scb:conditional-same-target-extend` | 33 | 34 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:dict-get-empty-list-default` | 1147 | 1148 | 1 | 0 | 0 | 1 | 1 |
| `py:scb:except-pass-silence` | 387 | 388 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:get-then-none-check` | 483 | 484 | 1 | 1 | 0 | 0 | 1 |
| `py:scb:if-pass-else-action` | 5 | 6 | 1 | 0 | 0 | 1 | 1 |
| `py:scb:isinstance-return-ladder` | 255 | 256 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:list-extend-from-loop` | 118 | 119 | 1 | 0 | 0 | 1 | 1 |
| `py:scb:manual-find-return-none` | 177 | 178 | 1 | 1 | 0 | 0 | 1 |
| `py:scb:optional-any` | 6 | 7 | 1 | 1 | 0 | 0 | 1 |
| `py:scb:raise-guard-ladder` | 1474 | 1475 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:redundant-continue` | 67 | 68 | 1 | 1 | 0 | 0 | 1 |
| `py:scb:set-add-loop` | 104 | 105 | 1 | 1 | 0 | 0 | 1 |
| `py:scb:type-equality` | 170 | 171 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:type-probe-ladder` | 441 | 442 | 1 | 0 | 1 | 0 | 1 |
| `py:scb:wrap-raise-fstring` | 488 | 489 | 1 | 1 | 0 | 0 | 1 |

Totals on 2026-12-15 at `3fc0a402db`: 117 rules, growth 1058, cut needed 241.

`py:ruff:PLR6201` has growth 24 and 23 findings in the three source directories. The scanner reports one more finding when it reads the whole tree in batches. The gate count decides.

## After the cleanup (2026-12-15, `ae7385520a` against `2638cc2d8e`)

The source cleanup changed 28 of the 33 scripts and kept behavior. On 2026-12-15 at `ae7385520a` the gate reports 21 rules above the base, with a total growth of 93 findings (before the cleanup: 117 rules and 1058 findings, at `3fc0a402db` on 2026-12-15). The gate, its rule list, and its scope did not change.

The cleanup ran in passes: a first pass on each skill, a second set of fixes for the rules still above the base, a third pass that reverted each form that was not equal to the old code, and the fixes from the code review. Each row gives the reason the rule still stands, and three kinds of reason occur. First, the fix changes behavior: the five `PTH` rows, `type-equality`, `empty-exception-subclass`, and `dataclass-count-explosion`. Second, the fix that was tried raised a count: the count of another rule (each row that names a second rule) or the count of the rule itself (`defensive-validator-returnmix`). Third, the fix needs something outside the allowed method: a higher Python floor (`UP017`, `PLR6301`), a new pack file (`INP001`), a baseline edit (`ARG001`), or a change to what the gate selects (`RUF100`). The `S404` row is a judgment from reading the call sites, not a measured attempt. The count columns are whole-tree counts from the gate. "Cut needed" is the number of findings that one copy of the source must lose.

| Rule | Base | Head | Growth | Cut needed | Why the rule stopped |
|---|---:|---:|---:|---:|---|
| `py:scb:dataclass-count-explosion` | 1995 | 2012 | 17 | 3 | The rule counts each `@dataclass`. The three skills hold 17 in one copy (2026-12-15, `ae7385520a`), and no two have the same fields. A removal needs a type change that alters equality, iteration, or `asdict` output. |
| `py:ruff:PTH118` | 519 | 527 | 8 | 2 | Each `os.path.join` result is a path string that goes to output or to a caller. `Path` gives a different string for a root such as `./x` and for a Windows root that git prints with forward slashes. |
| `py:ruff:INP001` | 2187 | 2194 | 7 | 2 | The seven files are import-only modules. The fix is an `__init__.py`: a new pack file (the pack holds 399 of 399 files on 2026-12-15, `ae7385520a`) that also changes how the scripts directory imports. |
| `py:ruff:RUF100` | 1567 | 1574 | 7 | 2 | The `# noqa: E402` comments are needed by the repository ruff configuration, because each import follows the `sys.path` setup. The gate runs ruff without `E402`, so it counts them as unused. |
| `py:scb:defensive-isinstance-return` | 1314 | 1321 | 7 | 2 | The checks read untrusted JSON from `gh`, `az`, and SARIF files. The positive form in `_read_one_sarif` raised `py:scb:redundant-return-none` from 8 to 9. |
| `py:scb:defensive-validator-returnmix` | 1144 | 1150 | 6 | 1 | Same functions as the row above. A split of `ado_pr` raised this rule from 5 to 6 in the ship scripts. |
| `py:scb:multi-none-or-chain` | 390 | 396 | 6 | 1 | The positive form in `ship_preflight.py` raised `py:scb:chained-none-check` from 0 to 1. Two findings are in `validate_review_marker.py`, a byte mirror of `scripts/validation/validate_review_marker.py`. |
| `py:ruff:PTH113` | 229 | 234 | 5 | 1 | `Path.is_file()` raises `PermissionError` on Python 3.10 to 3.13 when a parent directory is unreadable. `os.path.isfile` returns `False`. The cleanup form was reverted. |
| `py:ruff:PTH117` | 45 | 49 | 4 | 1 | `Path("/x").is_absolute()` is `False` on Windows before Python 3.13. `os.path.isabs("/x")` is `True`. The cleanup form in `detect_infrastructure.py` was reverted. |
| `py:ruff:PTH112` | 302 | 305 | 3 | 1 | `Path.is_dir()` has the same `PermissionError` difference as `PTH113`. The cleanup form was reverted. |
| `py:ruff:S404` | 2275 | 2280 | 5 | 1 | Ten modules import `subprocess` at run time to run `git`, `gh`, and `az` (2026-12-15, `ae7385520a`). `_ship_signals.py` also imports it, for type checks only, and the gate does not count that import. No module can use a helper of a module it already imports with the same arguments, encoding, and error handling. |
| `py:scb:repeated-if-return-error` | 123 | 127 | 4 | 1 | Each pair of adjacent checks returns a different message and remediation text. An `if`/`elif` form adds a `RET505` finding. |
| `py:scb:empty-exception-subclass` | 824 | 827 | 3 | 1 | `GitError`, `GitEnumerationError`, and `UsageError` are caught by type. A removal changes which errors a handler catches. |
| `py:scb:defensive-function-isinstance-heavy` | 438 | 440 | 2 | 1 | A split of `ado_pr` raised `py:scb:object-type-annotation` from 9 to 10. |
| `py:scb:isinstance-bool-exclusion` | 876 | 878 | 2 | 1 | The exact identity form (`is True or is False`) raised `py:scb:is-true-false-strict` from 5 to 7. |
| `py:scb:verbose-none-default` | 433 | 435 | 2 | 1 | The conditional expression in `_ship_signals.py` raised `py:scb:ternary-none-comparison` from 0 to 1. The other finding is in the mirror `validate_review_marker.py`. |
| `py:ruff:ARG001` | 1946 | 1947 | 1 | 1 | `_git_root_for_cwd` in `taste_lints.py` takes `cwd` as a cache key and does not read it. The form that reads `cwd` clears the finding and makes line 83 of `scripts/validation/unused_arguments_baseline.txt` stale, and the unused-argument gate fails on a stale line. The fix needs a baseline edit. |
| `py:ruff:PLR6301` | 24179 | 24180 | 1 | 1 | `ResultParser.error` overrides `argparse.ArgumentParser.error` and needs no `self`. `typing.override` needs Python 3.12, and the scripts support Python 3.10 (`_SUPPORT_FLOOR` in `scripts/validation/validate_python_syntax.py`). This needs the same owner decision as `UP017`. |
| `py:ruff:PTH120` | 1238 | 1239 | 1 | 1 | The truth value of `os.path.dirname(argv[0])` in `_ship_windows.py` decides if a Windows program name has a directory part (a CWE-427 guard). The `PureWindowsPath` form gives another result for `.`. |
| `py:ruff:UP017` | 414 | 415 | 1 | 1 | `datetime.now(timezone.utc)` in `_ship_common.py`. `datetime.UTC` needs Python 3.11, which removes Python 3.10 for the ship scripts. This needs an owner decision on the Python floor. |
| `py:scb:type-equality` | 170 | 171 | 1 | 1 | `type(pid) is int and pid > 1` in `_ship_signals.py` refuses a `bool` and an `int` subclass before a kill. `isinstance` changes that result. |

Totals on 2026-12-15 at `ae7385520a`: 21 rules, growth 93, cut needed 27.

## Open for the owner

The gate is red on the 21 rules above (2026-12-15, `ae7385520a`). An agent may not change the gate, its rule list, its scope, or its baseline, and the gate has no waiver. The options found are listed here. None is chosen here.

1. Python floor. `UP017` and `PLR6301` clear when the ship scripts need Python 3.12. `_SUPPORT_FLOOR` in `scripts/validation/validate_python_syntax.py` is `(3, 10)` on 2026-12-15.
2. One pack file slot. `INP001` needs a cut of 2 in one copy. One copy has 2 findings in the script directory of `review` and 5 in the script directory of `security-scan` (2026-12-15, `ae7385520a`), so one `__init__.py` in either directory gives the cut. That file is a new pack file. The delivery pack holds 399 of `packMaxFiles` 399 files on 2026-12-15 (`ae7385520a`), so the file needs `packMaxFiles` raised to 400. `HERMES_MAX_PACK_FILES` in `build/scripts/hermes_pack_config.py` is 400, so a second new file does not fit. This change did not measure which findings the new file adds.
3. One baseline line. `ARG001` clears when `_git_root_for_cwd` passes `cwd` to `_git_root` and line 83 of `scripts/validation/unused_arguments_baseline.txt` is removed. The brief for this change did not allow a baseline edit.
4. A wider cleanup. The gate counts the whole tree, so a cut of the same rule in a Python file outside the three skills also lowers the count. The brief for this change did not allow that method.
5. A gate decision. Any waiver or scope change for the generated copies is a change to the gate, which only the owner can decide.
6. No restore. With the three skills left out of the Hermes pack the growth is 0, and the Hermes part of issue #7591 stays open.

Why one pull request holds the cleanup and the restore: the gate compares each count with the merge base. A cleanup that merges first lowers the base counts of the five existing copies. The restore then adds a sixth copy, and nothing offsets it.
