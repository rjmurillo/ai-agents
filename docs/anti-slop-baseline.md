# Anti-slop enrollment baseline

Measured on 2026-11-29 at `3dde0f0b74542442e03503ea3465338f6472a754`.

1,064 rule counters, 333,194 findings, 396 counters with findings, and 668 at zero.

Reproduce with `uv run --frozen --extra dev python scripts/ci/anti_slop_ratchet.py --report`.
The gate compares every counter independently against the merge base and the merged tree.

## Findings by rule

| Rule | Count |
| --- | ---: |
| `py:ruff:S101` | 94,811 |
| `py:ruff:DOC201` | 29,614 |
| `py:ruff:PLR6301` | 24,346 |
| `py:scb:generic-with-any` | 13,380 |
| `py:ruff:TRY003` | 12,570 |
| `py:ruff:PLR2004` | 10,553 |
| `py:ruff:EM102` | 9,253 |
| `py:ruff:SLF001` | 6,304 |
| `py:scb:is-true-false-strict` | 6,157 |
| `py:scb:object-type-annotation` | 5,800 |
| `py:ruff:PLC2701` | 5,031 |
| `py:scb:section-banner-comment` | 4,943 |
| `py:ruff:DOC501` | 4,666 |
| `py:ruff:ANN401` | 4,346 |
| `py:ruff:EM101` | 3,645 |
| `py:ruff:S603` | 3,108 |
| `py:ruff:S607` | 2,671 |
| `py:ruff:TC003` | 2,393 |
| `py:complexity:high-cognitive` | 2,331 |
| `py:ruff:INP001` | 2,302 |
| `py:ruff:S404` | 2,278 |
| `py:ruff:FBT001` | 2,200 |
| `py:ruff:PLC0415` | 2,055 |
| `py:scb:dataclass-count-explosion` | 2,006 |
| `py:ruff:ARG001` | 1,955 |
| `py:ruff:EXE001` | 1,898 |
| `py:complexity:high` | 1,739 |
| `py:ruff:PT018` | 1,739 |
| `py:scb:verbose-list-append-loop` | 1,694 |
| `py:ruff:RUF100` | 1,596 |
| `py:scb:verbose-or-return` | 1,585 |
| `py:ruff:FBT003` | 1,567 |
| `py:ruff:ARG005` | 1,510 |
| `py:scb:raise-guard-ladder` | 1,475 |
| `py:ruff:PLR6201` | 1,454 |
| `py:scb:redundant-return-none` | 1,435 |
| `py:scb:isinstance-guard-raise` | 1,334 |
| `py:scb:defensive-isinstance-return` | 1,314 |
| `py:ruff:PLR0913` | 1,312 |
| `py:scb:consecutive-append-calls` | 1,283 |
| `py:ruff:PTH120` | 1,238 |
| `py:scb:go-style-err-tuple-return` | 1,193 |
| `py:scb:dict-get-zero-default` | 1,149 |
| `py:scb:dict-get-empty-list-default` | 1,147 |
| `py:scb:consecutive-if-same-variable` | 1,146 |
| `py:scb:defensive-validator-returnmix` | 1,144 |
| `py:scb:defensive-fstring-raise-heavy` | 1,039 |
| `py:ruff:ISC004` | 1,008 |
| `py:scb:verbose-and-return` | 902 |
| `py:ruff:PLR0917` | 896 |
| `py:scb:isinstance-bool-exclusion` | 888 |
| `py:ruff:PLC1901` | 883 |
| `py:scb:dict-get-empty-dict-default` | 878 |
| `py:scb:function-with-many-type-guards` | 874 |
| `py:scb:defensive-validator-function` | 858 |
| `py:scb:empty-exception-subclass` | 824 |
| `py:ruff:C901` | 798 |
| `py:ruff:PLW1510` | 797 |
| `py:scb:ternary-none-comparison` | 797 |
| `py:ruff:ARG002` | 791 |
| `py:ruff:PLR0911` | 785 |
| `py:ruff:FBT002` | 761 |
| `py:ruff:PTH100` | 757 |
| `py:scb:verbose-dict-update` | 702 |
| `py:ruff:RUF069` | 687 |
| `py:ruff:PLW0717` | 652 |
| `py:scb:repeated-if-continue` | 603 |
| `py:ruff:PERF401` | 587 |
| `py:ruff:TRY004` | 574 |
| `py:ruff:SIM117` | 535 |
| `py:ruff:PTH118` | 525 |
| `py:scb:deep-dict-access` | 507 |
| `py:ruff:PLR0914` | 500 |
| `py:ruff:FURB113` | 490 |
| `py:scb:wrap-raise-fstring` | 488 |
| `py:scb:get-then-none-check` | 484 |
| `py:ruff:ERA001` | 469 |
| `py:scb:if-none-raise` | 467 |
| `py:scb:type-probe-ladder` | 441 |
| `py:ruff:PLR0912` | 440 |
| `py:scb:defensive-function-isinstance-heavy` | 438 |
| `py:scb:verbose-none-default` | 433 |
| `py:ruff:PTH123` | 419 |
| `py:scb:chained-dict-get` | 416 |
| `py:ruff:UP017` | 414 |
| `py:ruff:FURB167` | 410 |
| `py:ruff:BLE001` | 393 |
| `py:scb:except-pass-silence` | 393 |
| `py:scb:multi-none-or-chain` | 391 |
| `py:ruff:RUF105` | 370 |
| `py:ruff:PT009` | 368 |
| `py:ruff:TC006` | 358 |
| `py:ruff:PTH112` | 310 |
| `py:scb:len-as-condition` | 309 |
| `py:scb:none-continue-in-loop` | 300 |
| `py:ruff:DOC402` | 290 |
| `py:ruff:FURB118` | 290 |
| `py:ruff:PT019` | 285 |
| `py:scb:pragma-no-cover-defensive` | 282 |
| `py:scb:nested-guard-invert` | 279 |
| `py:scb:manual-dict-counter-if-else` | 273 |
| `py:ruff:PLR0915` | 266 |
| `py:scb:return-none-guard-ladder` | 257 |
| `py:scb:bool-numeric-triple-guard` | 256 |
| `py:scb:isinstance-return-ladder` | 255 |
| `py:ruff:TC002` | 248 |
| `py:ruff:PTH113` | 238 |
| `py:scb:nested-if-no-else` | 237 |
| `py:scb:defensive-try-soup-function` | 231 |
| `py:scb:len-comparison` | 213 |
| `py:scb:defensive-if-return-same` | 209 |
| `py:scb:len-arity-raise` | 204 |
| `py:scb:chained-none-check` | 199 |
| `py:ruff:SIM102` | 187 |
| `py:ruff:S108` | 185 |
| `py:ruff:S105` | 181 |
| `py:ruff:TRY300` | 180 |
| `py:scb:conditional-same-target-append` | 179 |
| `py:scb:manual-find-return-none` | 178 |
| `py:ruff:FURB105` | 172 |
| `py:scb:type-equality` | 170 |
| `py:ruff:RUF059` | 151 |
| `py:ruff:FURB162` | 149 |
| `py:ruff:DTZ005` | 144 |
| `py:ruff:PLW1514` | 142 |
| `py:ruff:TRY301` | 132 |
| `py:scb:long-tuple-unpacking` | 130 |
| `py:ruff:SIM105` | 129 |
| `ts/anti-slop/require-readable-spacing` | 129 |
| `py:ruff:RUF005` | 127 |
| `py:scb:repeated-if-return-error` | 127 |
| `py:scb:triple-attr-none-default-chain` | 124 |
| `py:scb:redundant-str-in-fstring` | 120 |
| `py:ruff:DOC502` | 119 |
| `py:ruff:PT011` | 118 |
| `py:scb:dict-comprehension-from-keys` | 118 |
| `py:scb:list-extend-from-loop` | 118 |
| `py:scb:manual-dict-setdefault` | 117 |
| `py:ruff:RUF001` | 112 |
| `py:ruff:RUF043` | 110 |
| `py:ruff:RET505` | 109 |
| `py:ruff:RUF022` | 107 |
| `py:ruff:RUF031` | 106 |
| `py:scb:set-add-loop` | 104 |
| `py:scb:guard-return-none` | 102 |
| `py:scb:defensive-function-nullable-heavy` | 100 |
| `py:ruff:PT006` | 99 |
| `py:scb:unnecessary-elif` | 99 |
| `py:ruff:PTH105` | 98 |
| `py:ruff:F401` | 97 |
| `py:scb:verbose-dict-key-access` | 96 |
| `py:ruff:C420` | 95 |
| `py:ruff:FURB188` | 95 |
| `py:ruff:PTH109` | 91 |
| `py:ruff:TC001` | 84 |
| `py:ruff:PLC0414` | 83 |
| `py:ruff:RUF012` | 83 |
| `py:scb:trivial-wrapper` | 80 |
| `py:scb:json-dumps-then-loads` | 75 |
| `py:ruff:FURB110` | 74 |
| `py:ruff:PLR1702` | 74 |
| `py:ruff:PLR0904` | 73 |
| `py:scb:repeated-dict-key-assignment` | 73 |
| `py:ruff:PLR6104` | 72 |
| `py:ruff:PLW0603` | 72 |
| `py:ruff:SIM300` | 71 |
| `py:scb:except-bare-reraise` | 69 |
| `py:scb:redundant-continue` | 68 |
| `py:ruff:UP052` | 67 |
| `py:scb:del-unused-param` | 67 |
| `py:scb:dispatch-by-string-equality` | 67 |
| `py:ruff:PLW2901` | 66 |
| `py:ruff:S311` | 64 |
| `py:ruff:PTH110` | 63 |
| `py:ruff:SIM108` | 63 |
| `py:scb:redundant-none-empty-check` | 62 |
| `py:ruff:PIE810` | 60 |
| `py:ruff:RUF052` | 60 |
| `py:scb:empty-string-or` | 60 |
| `py:complexity:extreme` | 59 |
| `py:ruff:TRY400` | 57 |
| `py:ruff:FURB101` | 55 |
| `py:ruff:RUF056` | 55 |
| `py:scb:repetitive-list-append-elif` | 55 |
| `py:ruff:PLR5501` | 54 |
| `py:scb:manual-str-join` | 54 |
| `py:ruff:SIM905` | 52 |
| `py:ruff:FLY002` | 51 |
| `py:ruff:PTH108` | 51 |
| `py:scb:defensive-isinstance-raise-heavy` | 51 |
| `py:ruff:SIM103` | 50 |
| `py:scb:lambda-generator-throw` | 50 |
| `py:ruff:RUF039` | 49 |
| `py:ruff:PT001` | 48 |
| `py:ruff:RET504` | 48 |
| `py:ruff:RUF015` | 48 |
| `py:ruff:S106` | 48 |
| `py:scb:verbose-string-literal-plus-str` | 48 |
| `py:ruff:PTH117` | 47 |
| `py:ruff:SIM115` | 46 |
| `py:ruff:PLR1714` | 45 |
| `py:ruff:PTH201` | 45 |
| `py:ruff:PLR0916` | 43 |
| `py:ruff:PTH121` | 42 |
| `py:ruff:UP042` | 42 |
| `py:ruff:FURB142` | 40 |
| `py:ruff:PT007` | 40 |
| `py:ruff:PTH101` | 40 |
| `py:ruff:RUF027` | 40 |
| `py:ruff:PTH115` | 39 |
| `py:ruff:FURB192` | 38 |
| `py:ruff:PYI034` | 38 |
| `py:scb:dict-get-default-inside-keyerror-try` | 38 |
| `py:ruff:PLW0108` | 36 |
| `py:scb:init-populate-iterate-dict` | 36 |
| `py:ruff:FURB122` | 35 |
| `py:ruff:FURB140` | 35 |
| `py:ruff:FURB103` | 34 |
| `py:ruff:PT017` | 34 |
| `py:scb:conditional-same-target-subscript-assign` | 34 |
| `py:scb:dataclass-few-attributes` | 34 |
| `py:ruff:S606` | 33 |
| `py:scb:conditional-same-target-extend` | 33 |
| `py:scb:verbose-type-conversion-chain` | 30 |
| `py:scb:defensive-except-exception-heavy` | 29 |
| `py:scb:parse-and-fallback-exception` | 29 |
| `py:ruff:PLR0402` | 28 |
| `py:ruff:SIM118` | 27 |
| `py:scb:identity-wrapper-function` | 27 |
| `py:scb:tuple-value-err-caller-unpack` | 27 |
| `py:scb:unnecessary-lambda` | 27 |
| `py:ruff:A002` | 26 |
| `py:ruff:PTH119` | 25 |
| `py:scb:list-dict-keys` | 24 |
| `py:ruff:PTH211` | 23 |
| `py:ruff:RUF007` | 23 |
| `py:ruff:SIM114` | 23 |
| `py:ruff:C408` | 22 |
| `py:ruff:C401` | 21 |
| `py:ruff:PIE790` | 21 |
| `py:ruff:PTH116` | 21 |
| `py:ruff:PTH207` | 21 |
| `py:ruff:RUF021` | 21 |
| `py:scb:slice-assign-listcomp-self` | 21 |
| `py:scb:suffix-slice-removesuffix` | 21 |
| `py:scb:repeated-isinstance-validation` | 20 |
| `py:scb:set-generator-wrap` | 20 |
| `py:scb:split-magic-index` | 20 |
| `py:scb:init-populate-iterate-list` | 19 |
| `py:scb:json-loads-read` | 19 |
| `py:ruff:DTZ011` | 18 |
| `py:ruff:FURB156` | 18 |
| `py:scb:except-return-static-sentinel` | 18 |
| `py:scb:verbose-dict-iteration` | 18 |
| `py:ruff:PLC0207` | 17 |
| `py:ruff:PTH103` | 17 |
| `py:scb:manual-sum-loop` | 17 |
| `py:scb:sentinel-fallback-function` | 17 |
| `ts/anti-slop/require-safety-comment-for-type-assertion` | 17 |
| `py:ruff:FURB171` | 16 |
| `py:ruff:PIE807` | 16 |
| `py:ruff:PTH208` | 16 |
| `py:ruff:SIM110` | 16 |
| `py:scb:redundant-guard-same-return` | 16 |
| `py:scb:sorted-dict-keys-wrap` | 16 |
| `py:scb:update-if-present-dict` | 16 |
| `py:ruff:C416` | 15 |
| `py:scb:callable-any-return` | 15 |
| `py:scb:defensive-none-return-heavy` | 15 |
| `py:ruff:FURB157` | 14 |
| `py:ruff:S110` | 14 |
| `py:ruff:B903` | 13 |
| `py:ruff:FIX002` | 13 |
| `py:ruff:FURB189` | 13 |
| `py:ruff:ICN001` | 13 |
| `py:ruff:PERF402` | 13 |
| `py:ruff:PIE808` | 13 |
| `py:ruff:PLC0206` | 13 |
| `py:ruff:PT012` | 13 |
| `py:ruff:SIM401` | 13 |
| `py:ruff:TD002` | 13 |
| `py:ruff:TD003` | 13 |
| `py:scb:frozenset-list-wrap` | 13 |
| `py:scb:redundant-list-comprehension` | 13 |
| `py:scb:verbose-range-zero-start` | 13 |
| `py:ruff:DTZ007` | 12 |
| `py:ruff:ISC003` | 12 |
| `py:ruff:PT028` | 12 |
| `py:ruff:RET503` | 12 |
| `py:ruff:S310` | 12 |
| `py:ruff:S314` | 12 |
| `py:ruff:SLOT000` | 12 |
| `py:scb:double-guard-same-value` | 12 |
| `py:scb:manual-count-loop` | 12 |
| `py:scb:redundant-coerce-to-str` | 12 |
| `ts/factory/require-test-files` | 12 |
| `py:ruff:UP036` | 11 |
| `py:scb:return-ternary-or-none` | 11 |
| `py:ruff:S405` | 10 |
| `py:ruff:FURB136` | 9 |
| `py:ruff:RUF003` | 9 |
| `py:ruff:S608` | 9 |
| `py:scb:materialize-then-sort-return` | 9 |
| `py:ruff:PYI041` | 8 |
| `py:ruff:S324` | 8 |
| `py:scb:repeated-function-or-chain` | 8 |
| `py:scb:unnecessary-list-call` | 8 |
| `py:scb:dict-get-default-none` | 7 |
| `py:scb:manual-index-unpack` | 7 |
| `py:ruff:PLR1730` | 6 |
| `py:ruff:PT014` | 6 |
| `py:ruff:PT030` | 6 |
| `py:ruff:PYI055` | 6 |
| `py:ruff:RUF010` | 6 |
| `py:ruff:RUF019` | 6 |
| `py:ruff:RUF023` | 6 |
| `py:ruff:RUF055` | 6 |
| `py:ruff:SIM113` | 6 |
| `py:ruff:SIM910` | 6 |
| `py:scb:empty-init` | 6 |
| `py:scb:if-return-bool-else` | 6 |
| `py:scb:optional-any` | 6 |
| `py:scb:union-with-any` | 6 |
| `py:ruff:PLR0124` | 5 |
| `py:ruff:S605` | 5 |
| `py:scb:if-pass-else-action` | 5 |
| `ts/factory/errors-file-organization` | 5 |
| `ts/factory/filename-match-export` | 5 |
| `ts/factory/structured-logging` | 5 |
| `py:ruff:ARG004` | 4 |
| `py:ruff:PIE804` | 4 |
| `py:ruff:PLR1711` | 4 |
| `py:ruff:PTH111` | 4 |
| `py:ruff:RET501` | 4 |
| `py:ruff:RUF002` | 4 |
| `py:scb:dict-from-pairs-loop` | 4 |
| `py:scb:for-range-len` | 4 |
| `ts/factory/constants-file-organization` | 4 |
| `py:ruff:DTZ001` | 3 |
| `py:ruff:F822` | 3 |
| `py:ruff:LOG015` | 3 |
| `py:ruff:PERF102` | 3 |
| `py:ruff:PTH114` | 3 |
| `py:ruff:RUF009` | 3 |
| `py:ruff:S102` | 3 |
| `py:ruff:TC005` | 3 |
| `py:scb:manual-line-continuation-join` | 3 |
| `py:scb:returncode-int-cast` | 3 |
| `py:scb:tail-predicate-chain` | 3 |
| `py:scb:ternary-same-value` | 3 |
| `py:scb:verbose-dict-elif-updates` | 3 |
| `ts/factory/types-file-organization` | 3 |
| `py:ruff:ARG003` | 2 |
| `py:ruff:F821` | 2 |
| `py:ruff:FURB148` | 2 |
| `py:ruff:FURB152` | 2 |
| `py:ruff:PERF403` | 2 |
| `py:ruff:PT013` | 2 |
| `py:ruff:PT022` | 2 |
| `py:ruff:PTH104` | 2 |
| `py:ruff:S506` | 2 |
| `py:ruff:S604` | 2 |
| `py:scb:duplicate-wrapper-assign-branches` | 2 |
| `py:scb:lbyl-isfile-before-open` | 2 |
| `py:scb:membership-test-list-literal` | 2 |
| `py:scb:pointless-bool-cast` | 2 |
| `ts/anti-slop/no-known-value-widening` | 2 |
| `ts/anti-slop/no-runtime-typeof` | 2 |
| `py:ruff:FURB187` | 1 |
| `py:ruff:ISC001` | 1 |
| `py:ruff:PT008` | 1 |
| `py:ruff:PTH107` | 1 |
| `py:ruff:PTH122` | 1 |
| `py:ruff:PYI036` | 1 |
| `py:ruff:Q003` | 1 |
| `py:ruff:RET507` | 1 |
| `py:ruff:RUF028` | 1 |
| `py:ruff:RUF036` | 1 |
| `py:ruff:S103` | 1 |
| `py:ruff:S112` | 1 |
| `py:ruff:S306` | 1 |
| `py:scb:double-conversion-int-float` | 1 |
| `py:scb:fetchone-none-check` | 1 |
| `py:scb:int-float-coerce` | 1 |
| `py:scb:isinstance-return-constructor` | 1 |
| `py:scb:join-list-comprehension` | 1 |
| `py:scb:join-list-literal` | 1 |
| `py:scb:list-map-filter` | 1 |
| `py:scb:per-method-assert-not-none` | 1 |
| `py:scb:predicate-isinstance-wrapper` | 1 |
| `py:scb:repeated-validation-calls` | 1 |
| `py:scb:sorted-items-default-key` | 1 |
| `py:scb:wrapper-isvalid-oneliner` | 1 |
| `ts/anti-slop/no-array-filter-map` | 1 |
| `ts/anti-slop/no-conditional-empty-object-spread` | 1 |
| `ts/factory/no-exported-string-union-types` | 1 |

## Rules at zero

Each listed rule has a count of zero.

| Rules | Count |
| --- | ---: |
| `py:ruff:A001`, `py:ruff:A003`, `py:ruff:A004`, `py:ruff:A005`, `py:ruff:A006`, `py:ruff:AIR001`, `py:ruff:AIR002`, `py:ruff:AIR003`, `py:ruff:AIR004`, `py:ruff:AIR201`, `py:ruff:AIR202`, `py:ruff:AIR301`, `py:ruff:AIR302`, `py:ruff:AIR303`, `py:ruff:AIR304`, `py:ruff:AIR311`, `py:ruff:AIR312`, `py:ruff:AIR321` | 0 |
| `py:ruff:ASYNC100`, `py:ruff:ASYNC105`, `py:ruff:ASYNC109`, `py:ruff:ASYNC110`, `py:ruff:ASYNC115`, `py:ruff:ASYNC116`, `py:ruff:ASYNC119`, `py:ruff:ASYNC210`, `py:ruff:ASYNC212`, `py:ruff:ASYNC220`, `py:ruff:ASYNC221`, `py:ruff:ASYNC222`, `py:ruff:ASYNC230`, `py:ruff:ASYNC240`, `py:ruff:ASYNC250`, `py:ruff:ASYNC251`, `py:ruff:ASYNC401`, `py:ruff:B002` | 0 |
| `py:ruff:B003`, `py:ruff:B004`, `py:ruff:B005`, `py:ruff:B006`, `py:ruff:B007`, `py:ruff:B008`, `py:ruff:B009`, `py:ruff:B010`, `py:ruff:B011`, `py:ruff:B012`, `py:ruff:B013`, `py:ruff:B014`, `py:ruff:B015`, `py:ruff:B016`, `py:ruff:B017`, `py:ruff:B018`, `py:ruff:B019`, `py:ruff:B020` | 0 |
| `py:ruff:B021`, `py:ruff:B022`, `py:ruff:B023`, `py:ruff:B024`, `py:ruff:B025`, `py:ruff:B026`, `py:ruff:B027`, `py:ruff:B028`, `py:ruff:B029`, `py:ruff:B030`, `py:ruff:B031`, `py:ruff:B032`, `py:ruff:B033`, `py:ruff:B034`, `py:ruff:B035`, `py:ruff:B039`, `py:ruff:B043`, `py:ruff:B901` | 0 |
| `py:ruff:B904`, `py:ruff:B905`, `py:ruff:B909`, `py:ruff:B911`, `py:ruff:B912`, `py:ruff:C400`, `py:ruff:C402`, `py:ruff:C403`, `py:ruff:C404`, `py:ruff:C405`, `py:ruff:C406`, `py:ruff:C409`, `py:ruff:C410`, `py:ruff:C411`, `py:ruff:C413`, `py:ruff:C414`, `py:ruff:C415`, `py:ruff:C417` | 0 |
| `py:ruff:C418`, `py:ruff:C419`, `py:ruff:COM819`, `py:ruff:DJ001`, `py:ruff:DJ003`, `py:ruff:DJ006`, `py:ruff:DJ007`, `py:ruff:DJ008`, `py:ruff:DJ012`, `py:ruff:DJ013`, `py:ruff:DOC102`, `py:ruff:DOC202`, `py:ruff:DOC403`, `py:ruff:DTZ002`, `py:ruff:DTZ003`, `py:ruff:DTZ004`, `py:ruff:DTZ006`, `py:ruff:DTZ012` | 0 |
| `py:ruff:DTZ901`, `py:ruff:E711`, `py:ruff:E712`, `py:ruff:E713`, `py:ruff:E714`, `py:ruff:E721`, `py:ruff:E722`, `py:ruff:E741`, `py:ruff:E742`, `py:ruff:E743`, `py:ruff:EM103`, `py:ruff:EXE002`, `py:ruff:EXE003`, `py:ruff:EXE004`, `py:ruff:EXE005`, `py:ruff:F402`, `py:ruff:F403`, `py:ruff:F404` | 0 |
| `py:ruff:F405`, `py:ruff:F406`, `py:ruff:F407`, `py:ruff:F501`, `py:ruff:F502`, `py:ruff:F503`, `py:ruff:F504`, `py:ruff:F505`, `py:ruff:F506`, `py:ruff:F507`, `py:ruff:F508`, `py:ruff:F509`, `py:ruff:F521`, `py:ruff:F522`, `py:ruff:F523`, `py:ruff:F524`, `py:ruff:F525`, `py:ruff:F541` | 0 |
| `py:ruff:F601`, `py:ruff:F602`, `py:ruff:F621`, `py:ruff:F622`, `py:ruff:F631`, `py:ruff:F632`, `py:ruff:F633`, `py:ruff:F634`, `py:ruff:F701`, `py:ruff:F702`, `py:ruff:F704`, `py:ruff:F706`, `py:ruff:F707`, `py:ruff:F722`, `py:ruff:F811`, `py:ruff:F823`, `py:ruff:F841`, `py:ruff:F842` | 0 |
| `py:ruff:F901`, `py:ruff:FA100`, `py:ruff:FA102`, `py:ruff:FAST001`, `py:ruff:FAST002`, `py:ruff:FAST003`, `py:ruff:FIX001`, `py:ruff:FIX003`, `py:ruff:FIX004`, `py:ruff:FURB116`, `py:ruff:FURB129`, `py:ruff:FURB131`, `py:ruff:FURB132`, `py:ruff:FURB145`, `py:ruff:FURB154`, `py:ruff:FURB161`, `py:ruff:FURB163`, `py:ruff:FURB164` | 0 |
| `py:ruff:FURB166`, `py:ruff:FURB168`, `py:ruff:FURB169`, `py:ruff:FURB177`, `py:ruff:FURB180`, `py:ruff:FURB181`, `py:ruff:G001`, `py:ruff:G002`, `py:ruff:G003`, `py:ruff:G004`, `py:ruff:G010`, `py:ruff:G101`, `py:ruff:G201`, `py:ruff:G202`, `py:ruff:ICN002`, `py:ruff:ICN003`, `py:ruff:INT001`, `py:ruff:INT002` | 0 |
| `py:ruff:INT003`, `py:ruff:ISC002`, `py:ruff:LOG001`, `py:ruff:LOG002`, `py:ruff:LOG004`, `py:ruff:LOG007`, `py:ruff:LOG009`, `py:ruff:LOG014`, `py:ruff:N801`, `py:ruff:N802`, `py:ruff:N803`, `py:ruff:N804`, `py:ruff:N805`, `py:ruff:N806`, `py:ruff:N807`, `py:ruff:N811`, `py:ruff:N812`, `py:ruff:N813` | 0 |
| `py:ruff:N814`, `py:ruff:N815`, `py:ruff:N816`, `py:ruff:N817`, `py:ruff:N818`, `py:ruff:N999`, `py:ruff:NPY001`, `py:ruff:NPY002`, `py:ruff:NPY003`, `py:ruff:NPY201`, `py:ruff:PD002`, `py:ruff:PD003`, `py:ruff:PD004`, `py:ruff:PD007`, `py:ruff:PD008`, `py:ruff:PD009`, `py:ruff:PD010`, `py:ruff:PD011` | 0 |
| `py:ruff:PD012`, `py:ruff:PD013`, `py:ruff:PD015`, `py:ruff:PD101`, `py:ruff:PERF101`, `py:ruff:PERF203`, `py:ruff:PGH003`, `py:ruff:PGH004`, `py:ruff:PGH005`, `py:ruff:PIE794`, `py:ruff:PIE796`, `py:ruff:PIE800`, `py:ruff:PLC0105`, `py:ruff:PLC0131`, `py:ruff:PLC0132`, `py:ruff:PLC0205`, `py:ruff:PLC0208`, `py:ruff:PLC1802` | 0 |
| `py:ruff:PLC2401`, `py:ruff:PLC2403`, `py:ruff:PLC2801`, `py:ruff:PLC3002`, `py:ruff:PLE0100`, `py:ruff:PLE0101`, `py:ruff:PLE0115`, `py:ruff:PLE0116`, `py:ruff:PLE0117`, `py:ruff:PLE0118`, `py:ruff:PLE0211`, `py:ruff:PLE0237`, `py:ruff:PLE0241`, `py:ruff:PLE0302`, `py:ruff:PLE0303`, `py:ruff:PLE0304`, `py:ruff:PLE0305`, `py:ruff:PLE0307` | 0 |
| `py:ruff:PLE0308`, `py:ruff:PLE0309`, `py:ruff:PLE0604`, `py:ruff:PLE0605`, `py:ruff:PLE0643`, `py:ruff:PLE0704`, `py:ruff:PLE1132`, `py:ruff:PLE1141`, `py:ruff:PLE1142`, `py:ruff:PLE1205`, `py:ruff:PLE1206`, `py:ruff:PLE1300`, `py:ruff:PLE1307`, `py:ruff:PLE1310`, `py:ruff:PLE1507`, `py:ruff:PLE1519`, `py:ruff:PLE1520`, `py:ruff:PLE1700` | 0 |
| `py:ruff:PLE2502`, `py:ruff:PLE2510`, `py:ruff:PLE2512`, `py:ruff:PLE2513`, `py:ruff:PLE2514`, `py:ruff:PLE2515`, `py:ruff:PLE4703`, `py:ruff:PLR0133`, `py:ruff:PLR0202`, `py:ruff:PLR0203`, `py:ruff:PLR0206`, `py:ruff:PLR1704`, `py:ruff:PLR1708`, `py:ruff:PLR1712`, `py:ruff:PLR1716`, `py:ruff:PLR1722`, `py:ruff:PLR1733`, `py:ruff:PLR1736` | 0 |
| `py:ruff:PLR2044`, `py:ruff:PLW0120`, `py:ruff:PLW0127`, `py:ruff:PLW0128`, `py:ruff:PLW0129`, `py:ruff:PLW0131`, `py:ruff:PLW0133`, `py:ruff:PLW0177`, `py:ruff:PLW0211`, `py:ruff:PLW0244`, `py:ruff:PLW0245`, `py:ruff:PLW0406`, `py:ruff:PLW0602`, `py:ruff:PLW0604`, `py:ruff:PLW0642`, `py:ruff:PLW0711`, `py:ruff:PLW1501`, `py:ruff:PLW1507` | 0 |
| `py:ruff:PLW1508`, `py:ruff:PLW1509`, `py:ruff:PLW1641`, `py:ruff:PLW2101`, `py:ruff:PLW3201`, `py:ruff:PLW3301`, `py:ruff:PT002`, `py:ruff:PT003`, `py:ruff:PT010`, `py:ruff:PT015`, `py:ruff:PT016`, `py:ruff:PT020`, `py:ruff:PT021`, `py:ruff:PT023`, `py:ruff:PT024`, `py:ruff:PT025`, `py:ruff:PT026`, `py:ruff:PT027` | 0 |
| `py:ruff:PT029`, `py:ruff:PT031`, `py:ruff:PTH102`, `py:ruff:PTH106`, `py:ruff:PTH124`, `py:ruff:PTH202`, `py:ruff:PTH203`, `py:ruff:PTH204`, `py:ruff:PTH205`, `py:ruff:PTH206`, `py:ruff:PTH210`, `py:ruff:PYI001`, `py:ruff:PYI002`, `py:ruff:PYI003`, `py:ruff:PYI004`, `py:ruff:PYI005`, `py:ruff:PYI006`, `py:ruff:PYI007` | 0 |
| `py:ruff:PYI008`, `py:ruff:PYI009`, `py:ruff:PYI010`, `py:ruff:PYI011`, `py:ruff:PYI012`, `py:ruff:PYI013`, `py:ruff:PYI014`, `py:ruff:PYI015`, `py:ruff:PYI016`, `py:ruff:PYI017`, `py:ruff:PYI018`, `py:ruff:PYI019`, `py:ruff:PYI020`, `py:ruff:PYI021`, `py:ruff:PYI024`, `py:ruff:PYI025`, `py:ruff:PYI026`, `py:ruff:PYI029` | 0 |
| `py:ruff:PYI030`, `py:ruff:PYI032`, `py:ruff:PYI033`, `py:ruff:PYI035`, `py:ruff:PYI042`, `py:ruff:PYI043`, `py:ruff:PYI044`, `py:ruff:PYI045`, `py:ruff:PYI046`, `py:ruff:PYI047`, `py:ruff:PYI048`, `py:ruff:PYI049`, `py:ruff:PYI050`, `py:ruff:PYI051`, `py:ruff:PYI052`, `py:ruff:PYI053`, `py:ruff:PYI054`, `py:ruff:PYI056` | 0 |
| `py:ruff:PYI057`, `py:ruff:PYI058`, `py:ruff:PYI059`, `py:ruff:PYI061`, `py:ruff:PYI062`, `py:ruff:PYI063`, `py:ruff:PYI064`, `py:ruff:PYI066`, `py:ruff:Q001`, `py:ruff:Q002`, `py:ruff:Q004`, `py:ruff:RET502`, `py:ruff:RET506`, `py:ruff:RET508`, `py:ruff:RSE102`, `py:ruff:RUF006`, `py:ruff:RUF008`, `py:ruff:RUF013` | 0 |
| `py:ruff:RUF016`, `py:ruff:RUF017`, `py:ruff:RUF018`, `py:ruff:RUF020`, `py:ruff:RUF024`, `py:ruff:RUF026`, `py:ruff:RUF029`, `py:ruff:RUF030`, `py:ruff:RUF032`, `py:ruff:RUF033`, `py:ruff:RUF034`, `py:ruff:RUF037`, `py:ruff:RUF038`, `py:ruff:RUF040`, `py:ruff:RUF041`, `py:ruff:RUF045`, `py:ruff:RUF046`, `py:ruff:RUF047` | 0 |
| `py:ruff:RUF048`, `py:ruff:RUF049`, `py:ruff:RUF050`, `py:ruff:RUF051`, `py:ruff:RUF053`, `py:ruff:RUF054`, `py:ruff:RUF057`, `py:ruff:RUF058`, `py:ruff:RUF060`, `py:ruff:RUF061`, `py:ruff:RUF063`, `py:ruff:RUF064`, `py:ruff:RUF065`, `py:ruff:RUF066`, `py:ruff:RUF067`, `py:ruff:RUF068`, `py:ruff:RUF070`, `py:ruff:RUF071` | 0 |
| `py:ruff:RUF072`, `py:ruff:RUF073`, `py:ruff:RUF074`, `py:ruff:RUF075`, `py:ruff:RUF077`, `py:ruff:RUF101`, `py:ruff:RUF102`, `py:ruff:RUF103`, `py:ruff:RUF104`, `py:ruff:RUF106`, `py:ruff:RUF200`, `py:ruff:RUF201`, `py:ruff:RUF202`, `py:ruff:S104`, `py:ruff:S107`, `py:ruff:S113`, `py:ruff:S201`, `py:ruff:S202` | 0 |
| `py:ruff:S301`, `py:ruff:S302`, `py:ruff:S303`, `py:ruff:S304`, `py:ruff:S305`, `py:ruff:S307`, `py:ruff:S308`, `py:ruff:S312`, `py:ruff:S313`, `py:ruff:S315`, `py:ruff:S316`, `py:ruff:S317`, `py:ruff:S318`, `py:ruff:S319`, `py:ruff:S321`, `py:ruff:S323`, `py:ruff:S401`, `py:ruff:S402` | 0 |
| `py:ruff:S403`, `py:ruff:S406`, `py:ruff:S407`, `py:ruff:S408`, `py:ruff:S409`, `py:ruff:S411`, `py:ruff:S412`, `py:ruff:S413`, `py:ruff:S415`, `py:ruff:S501`, `py:ruff:S502`, `py:ruff:S503`, `py:ruff:S504`, `py:ruff:S505`, `py:ruff:S507`, `py:ruff:S508`, `py:ruff:S509`, `py:ruff:S601` | 0 |
| `py:ruff:S602`, `py:ruff:S609`, `py:ruff:S610`, `py:ruff:S611`, `py:ruff:S612`, `py:ruff:S701`, `py:ruff:S702`, `py:ruff:S704`, `py:ruff:SIM101`, `py:ruff:SIM107`, `py:ruff:SIM109`, `py:ruff:SIM112`, `py:ruff:SIM116`, `py:ruff:SIM201`, `py:ruff:SIM202`, `py:ruff:SIM208`, `py:ruff:SIM210`, `py:ruff:SIM211` | 0 |
| `py:ruff:SIM212`, `py:ruff:SIM220`, `py:ruff:SIM221`, `py:ruff:SIM222`, `py:ruff:SIM223`, `py:ruff:SIM911`, `py:ruff:SLOT001`, `py:ruff:SLOT002`, `py:ruff:T100`, `py:ruff:TC004`, `py:ruff:TC007`, `py:ruff:TC008`, `py:ruff:TC010`, `py:ruff:TD001`, `py:ruff:TD004`, `py:ruff:TD005`, `py:ruff:TD006`, `py:ruff:TD007` | 0 |
| `py:ruff:TID251`, `py:ruff:TID253`, `py:ruff:TRY002`, `py:ruff:TRY201`, `py:ruff:TRY203`, `py:ruff:TRY401`, `py:ruff:UP001`, `py:ruff:UP003`, `py:ruff:UP004`, `py:ruff:UP005`, `py:ruff:UP006`, `py:ruff:UP007`, `py:ruff:UP008`, `py:ruff:UP009`, `py:ruff:UP010`, `py:ruff:UP011`, `py:ruff:UP012`, `py:ruff:UP013` | 0 |
| `py:ruff:UP014`, `py:ruff:UP015`, `py:ruff:UP018`, `py:ruff:UP019`, `py:ruff:UP020`, `py:ruff:UP021`, `py:ruff:UP022`, `py:ruff:UP023`, `py:ruff:UP024`, `py:ruff:UP025`, `py:ruff:UP026`, `py:ruff:UP028`, `py:ruff:UP029`, `py:ruff:UP030`, `py:ruff:UP031`, `py:ruff:UP032`, `py:ruff:UP033`, `py:ruff:UP034` | 0 |
| `py:ruff:UP035`, `py:ruff:UP037`, `py:ruff:UP039`, `py:ruff:UP040`, `py:ruff:UP041`, `py:ruff:UP043`, `py:ruff:UP044`, `py:ruff:UP045`, `py:ruff:UP046`, `py:ruff:UP047`, `py:ruff:UP048`, `py:ruff:UP049`, `py:ruff:UP050`, `py:ruff:UP051`, `py:ruff:YTT101`, `py:ruff:YTT102`, `py:ruff:YTT103`, `py:ruff:YTT201` | 0 |
| `py:ruff:YTT202`, `py:ruff:YTT203`, `py:ruff:YTT204`, `py:ruff:YTT301`, `py:ruff:YTT302`, `py:ruff:YTT303`, `py:scb:bool-comparison`, `py:scb:boolean-return-if-else`, `py:scb:chained-comparison-opportunity`, `py:scb:check-key-in-dict-keys`, `py:scb:comprehension-used-but-ignored-result`, `py:scb:dataclass-tagged-union-discriminator`, `py:scb:defensive-or-empty`, `py:scb:dict-get-empty-string-default`, `py:scb:duplicate-regex-return`, `py:scb:duplicate-tuple-return-branches`, `py:scb:duplicate-wrapper-return-branches`, `py:scb:duplicated-if-condition` | 0 |
| `py:scb:except-oserror-ioerror-pair`, `py:scb:fixed-chunk-file-hash`, `py:scb:identity-dict-comprehension`, `py:scb:isinstance-then-bound-check`, `py:scb:items-unused-key`, `py:scb:items-unused-value`, `py:scb:legacy-typing-capitalized-imports`, `py:scb:list-self-concat`, `py:scb:list-wrap-list`, `py:scb:listcomp-in-builtin-call`, `py:scb:manual-bool-str-parse`, `py:scb:manual-dict-get-assign`, `py:scb:manual-float-dot-check`, `py:scb:manual-min-max`, `py:scb:manual-quote-strip`, `py:scb:manual-removeprefix-replace`, `py:scb:manual-set-union-loop`, `py:scb:multiple-isinstance-or` | 0 |
| `py:scb:mutual-isinstance-or-and`, `py:scb:nested-attribute-guard-chain`, `py:scb:optional-param-self-getter-fallback`, `py:scb:oswalk-relpath-sep-replace`, `py:scb:pointless-lambda-call`, `py:scb:redundant-blank-check`, `py:scb:redundant-bool-in-condition`, `py:scb:redundant-bool-ternary`, `py:scb:set-literal-list`, `py:scb:sorted-key-indexed-dict-comprehension`, `py:scb:sorted-list-comprehension-wrap`, `py:scb:stdout-or-if-stdout`, `py:scb:swallow-exception-pass-multi-stmt`, `py:scb:tokenizer-char-append-branch`, `py:scb:unnecessary-cast-str`, `py:scb:unnecessary-else-raise`, `py:scb:value-compare-return-ladder`, `py:scb:verbose-missing-remove-loop` | 0 |
| `py:scb:verbose-sorted-list`, `py:scb:verbose-string-concat-str`, `ts/anti-slop/no-chained-type-assertions`, `ts/anti-slop/no-module-mocking`, `ts/anti-slop/no-object-parameters`, `ts/anti-slop/no-reduce-accumulator-copy`, `ts/anti-slop/no-reflect-apply`, `ts/anti-slop/no-reflect-get`, `ts/anti-slop/no-shape-in-symbol-names`, `ts/anti-slop/no-unknown-parameters`, `ts/anti-slop/no-unknown-returns`, `ts/anti-slop/no-unknown-type-aliases`, `ts/anti-slop/no-unsafe-dictionary-type`, `ts/anti-slop/no-widen-then-assert`, `ts/factory/enum-file-organization`, `ts/factory/no-exported-function-expressions`, `ts/factory/no-log-exception-with-throw`, `ts/factory/test-file-location` | 0 |
| `ts/factory/test-utils-organization`, `ts/oxc/no-accumulating-spread` | 0 |
