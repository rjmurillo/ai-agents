# Anti-slop rule adoption map

Inventory at `e562a3af4c8d58dea612eaa2505bb5235f80a47e` (2026-11-29).
Use upstream rule implementations without local changes. The existing ratchets
compare a separate count for every rule. The initial enrollment establishes
the measured baseline; subsequent changes must hold or reduce each count.
The blocking scans count Ruff diagnostics with its built-in `--ignore-noqa`
option. The scanner rejects inline ast-grep and Oxlint disable directives.

## Existing enforcement

| Control | Implementation and blocking path |
| --- | --- |
| Python lint, names, types, and complexity | `pyproject.toml` selects Ruff E, F, W, I, N, UP, B, ANN, RUF100, C90, and selected security rules. C901 has a threshold of 15. `scripts/ci/ruff_ratchet.py` blocks new findings on changed lines. `scripts/ci/ruff_count_ratchet.py` blocks whole-tree count increases. |
| Type safety | Strict mypy with documented module overrides; changed-file mypy ratchet; separate type-ignore count ratchet. |
| Unused code | Ruff F, `check_unused_arguments.py` (ARG001-ARG005 with a shrink-only finding baseline), `check_unreachable_code.py`. |
| Duplication and dependencies | jscpd fingerprint baseline, duplicate test helper check, deptry, dependency version drift, import-linter contracts. |
| Structural style | `taste_lints.py` checks file size, naming, complexity and skill size. The taste error count ratchet is blocking. |
| Portability and syntax | Whole-tree Python syntax floor, subprocess encoding validation and count ratchet, interpreter portability. |
| Test and eval quality | Required pytest partitions, collection check, mutation harness guard, skill rewrite evidence gate (ADR-127), TypeScript CLI typecheck and tests. |
| Gate location | `scripts/validation/pre_pr_sequence.py` calls `checks_ratchet.validate_count_ratchets` and other validators. Required CI runs the ratchets in `pytest.yml` and `pr-validation.yml`. `merge_tree_ratchet_registry.py` protects the result of concurrent merges. |

## Sources

| Source | Revision | License file |
| --- | --- | --- |
| [Anti-slop](https://github.com/dmmulroy/anti-slop/tree/63dbb09f73438e550a6991dc6d778f979ffbf183) | `63dbb09f73438e550a6991dc6d778f979ffbf183` | MIT |
| [Factory ESLint plugin](https://github.com/Factory-AI/eslint-plugin/tree/e713ca4f0376c4389a80a8dff23da368a487e8f5) | `e713ca4f0376c4389a80a8dff23da368a487e8f5` | Apache-2.0 |
| [SlopCodeBench](https://github.com/SprocketLab/slop-code-bench/tree/de70a479acce7b565d2d0c772f48d7c881c15510) | `de70a479acce7b565d2d0c772f48d7c881c15510` | MIT |
| [scb-check](https://github.com/gabeorlanski/scb-check/tree/a8618228939def726c2ec48b354693e5aa1999d5) | `a8618228939def726c2ec48b354693e5aa1999d5` | Apache-2.0 |

Factory and scb-check have MIT package metadata and Apache-2.0 LICENSE files.
Preserve the license files and notices when incorporating their code.
[Horthy's talk](https://www.youtube.com/watch?v=-NFMsM2y0Vk) identifies the
linting practice at 11:35. Its public description links the manifesto, with
no direct rule-repository links. Anti-slop is the matching Oxlint project.
At the pinned revisions it has 18 generic custom rules, five Effect rules,
and one native Oxlint rule. Factory exports 23 custom rules. SlopCodeBench's
measurement code delegates verbosity rules to scb-check, which has 197
ast-grep rules and two structural rules.

## Anti-slop (JS/TS)

Applies to tracked JS and TS, including the CLI, its tests, and repository
configuration. The scanner excludes its vendored rule files and third-party
`pierre-diffs.js` assets. Use the upstream ruleset and its generic rules.

| Rules | Disposition | Reason |
| --- | --- | --- |
| `no-array-filter-map`, `no-chained-type-assertions`, `no-conditional-empty-object-spread`, `no-known-value-widening`, `no-module-mocking`, `no-object-parameters`, `no-reduce-accumulator-copy`, `no-reflect-apply`, `no-reflect-get`, `no-runtime-typeof`, `no-shape-in-symbol-names`, `no-unknown-parameters`, `no-unknown-returns`, `no-unknown-type-aliases`, `no-widen-then-assert`, `require-readable-spacing`, `require-safety-comment-for-type-assertion`, `oxc/no-accumulating-spread` | Adopt as-is | Generic upstream rules apply to the repository's JS/TS code. |
| `no-unsafe-dictionary-type` | Reject | Upstream `shared/dictionary-types.ts` can recurse without termination during generic alias analysis. Keep the pinned source unchanged. |
| `no-manual-effect-error-tag`, `no-manual-tag-comparison`, `no-manual-tagged-construction`, `no-service-constructor-imports`, `prefer-effect-match` | Reject | These are specifically for Effect, a framework absent from the repository. |

The pinned `no-module-mocking` rule recognizes Jest and Vitest APIs. It does
not cover Bun's mocking API. The Reflect rules and generic alias rules also
have upstream AST coverage limits. Use their original behavior and update
the pin when upstream improves it.

## Factory ESLint plugin (JS/TS)

| Rules | Disposition | Reason |
| --- | --- | --- |
| `enum-file-organization`, `types-file-organization`, `constants-file-organization`, `errors-file-organization`, `test-utils-organization`, `test-file-location`, `no-exported-function-expressions`, `no-exported-string-union-types`, `require-test-files`, `structured-logging`, `no-log-exception-with-throw` | Adopt as-is | General file, interface, test, and logging rules. Existing CLI conventions become baseline debt. |
| `filename-match-export` | Adapt (configuration only) | Use the published `ignoredFiles` option to accept `constants.ts` and `constants.tsx` required by Factory’s constants rule. |
| `jest-mock-absolute-paths`, `jest-mock-require-actual`, `no-unstable-mock-module` | Reject | These target Jest-specific APIs. The CLI uses Bun. |
| `require-route-middleware`, `require-v0-route-handle-middleware`, `require-v0-strict-schemas` | Reject | No Next.js or Express application routes. |
| `require-tsx-test-stories-files`, `restrict-tsx-components`, `no-dynamic-styled-components`, `no-plain-html-text-elements`, `no-use-effect-in-hooks` | Reject | No React or TSX application. |

Factory's preset configurations extend several other ESLint packages. This
map covers its own exported rules, as requested.

## SlopCodeBench Python rules

The benchmark uses the `scb-check` rule catalog. Every upstream pattern in the
pinned catalog is listed below. The rule map records the individual IDs even
when the same disposition applies to a whole upstream file.

The isolated Python tool environment locks scb-check to its upstream commit.
The scanner uses the package's unmodified pattern resource. It scans tracked
`.py` and `.pyi` files, including generated copies. The intentional scanner-answer-key directory
`.project-toolkit/security/benchmarks/vulnerable_samples/` is outside this
quality scan, as are symlinks to already-present source.

| Upstream group | Rule IDs | Disposition |
| --- | --- | --- |
| boolean_and_comparison (16) | `chained-comparison-opportunity`, `bool-comparison`, `chained-none-check`, `empty-string-or`, `pointless-bool-cast`, `redundant-bool-in-condition`, `redundant-bool-ternary`, `redundant-none-empty-check`, `len-as-condition`, `len-comparison`, `type-equality`, `multiple-isinstance-or`, `isinstance-bool-exclusion`, `is-true-false-strict`, `bool-numeric-triple-guard`, `mutual-isinstance-or-and` | Adopt as-is |
| conditionals (46) | `duplicated-if-condition`, `isinstance-return-ladder`, `manual-min-max`, `nested-if-no-else`, `nested-guard-invert`, `repeated-if-continue`, `repeated-if-return-error`, `repeated-validation-calls`, `ternary-same-value`, `repeated-function-or-chain`, `value-compare-return-ladder`, `repetitive-list-append-elif`, `boolean-return-if-else`, `consecutive-if-same-variable`, `nested-attribute-guard-chain`, `repeated-isinstance-validation`, `ternary-none-comparison`, `fetchone-none-check`, `guard-return-none`, `if-none-raise`, `if-return-bool-else`, `unnecessary-elif`, `unnecessary-else-raise`, `verbose-and-return`, `verbose-none-default`, `verbose-or-return`, `defensive-isinstance-return`, `defensive-if-return-same`, `return-ternary-or-none`, `if-pass-else-action`, `defensive-or-empty`, `redundant-guard-same-return`, `duplicate-wrapper-return-branches`, `conditional-same-target-append`, `conditional-same-target-extend`, `conditional-same-target-subscript-assign`, `duplicate-wrapper-assign-branches`, `duplicate-tuple-return-branches`, `tail-predicate-chain`, `duplicate-regex-return`, `lbyl-isfile-before-open`, `stdout-or-if-stdout`, `double-guard-same-value`, `tuple-value-err-caller-unpack`, `optional-param-self-getter-fallback`, `isinstance-then-bound-check` | Adopt as-is |
| defensive (26) | `defensive-fstring-raise-heavy`, `defensive-isinstance-raise-heavy`, `defensive-none-return-heavy`, `defensive-try-soup-function`, `defensive-except-exception-heavy`, `defensive-validator-function`, `defensive-validator-returnmix`, `defensive-function-isinstance-heavy`, `defensive-function-nullable-heavy`, `type-probe-ladder`, `multi-none-or-chain`, `isinstance-guard-raise`, `isinstance-return-constructor`, `wrap-raise-fstring`, `except-return-static-sentinel`, `triple-attr-none-default-chain`, `redundant-coerce-to-str`, `none-continue-in-loop`, `parse-and-fallback-exception`, `return-none-guard-ladder`, `raise-guard-ladder`, `function-with-many-type-guards`, `sentinel-fallback-function`, `dispatch-by-string-equality`, `go-style-err-tuple-return`, `len-arity-raise` | Adopt as-is |
| dict_patterns (29) | `chained-dict-get`, `repeated-dict-key-assignment`, `dict-get-zero-default`, `dict-get-empty-string-default`, `dict-get-empty-list-default`, `dict-get-empty-dict-default`, `dict-get-default-none`, `check-key-in-dict-keys`, `list-dict-keys`, `manual-dict-setdefault`, `verbose-dict-key-access`, `verbose-dict-update`, `verbose-dict-elif-updates`, `verbose-dict-iteration`, `items-unused-value`, `items-unused-key`, `manual-dict-get-assign`, `manual-dict-counter-if-else`, `sorted-dict-keys-wrap`, `sorted-key-indexed-dict-comprehension`, `dict-comprehension-from-keys`, `dict-get-default-inside-keyerror-try`, `deep-dict-access`, `get-then-none-check`, `init-populate-iterate-dict`, `sorted-items-default-key`, `identity-dict-comprehension`, `dict-from-pairs-loop`, `update-if-present-dict` | Adopt as-is |
| loops_and_comprehensions (35) | `comprehension-used-but-ignored-result`, `for-range-len`, `unnecessary-list-call`, `list-map-filter`, `listcomp-in-builtin-call`, `membership-test-list-literal`, `list-wrap-list`, `set-literal-list`, `list-self-concat`, `list-extend-from-loop`, `join-list-literal`, `join-list-comprehension`, `manual-sum-loop`, `manual-count-loop`, `set-add-loop`, `sorted-list-comprehension-wrap`, `set-generator-wrap`, `redundant-list-comprehension`, `consecutive-append-calls`, `verbose-list-append-loop`, `init-populate-iterate-list`, `materialize-then-sort-return`, `manual-find-return-none`, `verbose-missing-remove-loop`, `frozenset-list-wrap`, `verbose-range-zero-start`, `verbose-sorted-list`, `redundant-continue`, `long-tuple-unpacking`, `manual-index-unpack`, `split-magic-index`, `slice-assign-listcomp-self`, `redundant-blank-check`, `manual-set-union-loop`, `fixed-chunk-file-hash` | Adopt as-is |
| misc (23) | `pointless-lambda-call`, `unnecessary-lambda`, `empty-init`, `redundant-return-none`, `swallow-exception-pass-multi-stmt`, `tokenizer-char-append-branch`, `except-bare-reraise`, `except-pass-silence`, `except-oserror-ioerror-pair`, `pragma-no-cover-defensive`, `per-method-assert-not-none`, `del-unused-param`, `wrapper-isvalid-oneliner`, `manual-removeprefix-replace`, `section-banner-comment`, `dataclass-count-explosion`, `dataclass-few-attributes`, `dataclass-tagged-union-discriminator`, `empty-exception-subclass`, `identity-wrapper-function`, `predicate-isinstance-wrapper`, `lambda-generator-throw`, `oswalk-relpath-sep-replace` | Adopt as-is |
| type_annotations (6) | `generic-with-any`, `union-with-any`, `optional-any`, `callable-any-return`, `object-type-annotation`, `legacy-typing-capitalized-imports` | Adopt as-is |
| type_conversions (16) | `manual-str-join`, `json-dumps-then-loads`, `json-loads-read`, `int-float-coerce`, `unnecessary-cast-str`, `redundant-str-in-fstring`, `verbose-type-conversion-chain`, `double-conversion-int-float`, `verbose-string-concat-str`, `verbose-string-literal-plus-str`, `manual-quote-strip`, `manual-bool-str-parse`, `manual-float-dot-check`, `manual-line-continuation-join`, `returncode-int-cast`, `suffix-slice-removesuffix` | Adopt as-is |

### Structural metrics

| Rule or metric | Disposition | Reason |
| --- | --- | --- |
| `trivial-wrapper` | Reject | The upstream default whole-project structural analysis took 110.04 seconds and 3.42 GB RSS on 2026-11-29. The required merge-queue count-ratchet runtime test has a 100-second budget for the entire registry. |
| `low-use-short-function` | Reject | Disabled by default upstream. Its opt-in whole-tree analysis was still resolving call sites after 307.74 seconds and 5.95 GB RSS on 2026-11-29. This exceeds the same budget. |
| High cyclomatic and cognitive complexity, extreme complexity | Reject | The upstream symbol analysis exceeds the 100-second merge-queue budget. The published Ruff C901 rule, included in the benchmark selectors, counts functions above cyclomatic complexity 10. |
| Clone detection | Already enforced | The repository already uses jscpd with a shrink-only clone fingerprint baseline. |
| Unused variables | Already enforced | Ruff F841. |
| Benchmark `ty` type-check diagnostics | Reject | Existing strict mypy is the repository's blocking Python type authority. The benchmark's second type-checker output is an analytics metric. |
| Benchmark waste metrics `single_use_functions`, `single_use_variables`, `single_method_classes` | Reject | These are per-file benchmark analytics. A static call count does not account for external callers, plugin entry points, or test seams. One-method classes and single-use variables can be valid abstractions. |
| Benchmark waste metric `trivial_wrappers` | Reject | The upstream scb-check pattern catalog already includes direct wrapper detectors. This benchmark analytics count would introduce a second heuristic for the same category. |
| Verbosity and erosion composites, dependency graph and LLM rubric scores | Reject | Aggregate benchmark scores and rubric judgments have no independent deterministic per-rule violation count. The individual rules and high-complexity counts remain the blocking controls. |

### Benchmark Ruff selectors

SlopCodeBench's `constants.py` selects these Ruff rule families and individual
codes for its lint metric. Use the upstream selection on the repository's
locked Ruff version. The existing base Ruff and unused-argument gates remain
in place.

| Upstream selectors | Disposition | Reason |
| --- | --- | --- |
| `B`, `N`, `E711`, `E712`, `E713`, `E714`, `E721`, `E722`, `E741`, `E742`, `E743`, `F`, `F841`, `UP`, `ARG` | Already enforced | Existing Ruff and unused-argument gates cover these rules. The benchmark scan also uses the upstream selector set. |
| `AIR`, `ERA`, `FAST`, `ANN401`, `ASYNC`, `S`, `BLE`, `FBT`, `A001`, `A002`, `A003`, `A004`, `A005`, `A006`, `COM819`, `C4`, `DTZ`, `T10`, `DJ`, `EXE`, `FIX`, `FA`, `INT`, `ISC`, `ICN`, `LOG`, `INP`, `PIE`, `PYI`, `PT`, `Q001`, `Q002`, `Q003`, `Q004`, `RSE`, `RET`, `SLF`, `SIM`, `SLOT`, `TID251`, `TID253`, `TD`, `TC`, `PTH`, `FLY`, `C90`, `NPY`, `PD`, `PERF`, `DOC`, `PLC`, `PLE`, `PLR`, `PLW`, `FURB`, `RUF`, `TRY`, `PGH`, `G`, `YTT`, `EM` | Adopt as-is | Published benchmark rule selectors and default thresholds, including C90 at 10. |
