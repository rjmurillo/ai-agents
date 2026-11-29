# SlopCodeBench Python rule provenance

The independent `uv.lock` pins the unmodified
[scb-check](https://github.com/gabeorlanski/scb-check/tree/a8618228939def726c2ec48b354693e5aa1999d5)
package at revision `a8618228939def726c2ec48b354693e5aa1999d5`. The upstream
license file contains Apache-2.0 terms. The package requires tree-sitter 0.25.2,
which conflicts with the repository's 0.26.1. The isolated project runs under
Python 3.14 and does not alter the main environment's dependency versions.

The scanner reads all 197 original pattern definitions from the installed
package. It invokes the pinned ast-grep binary in batches and verifies rule
and file coverage because the upstream convenience runner converts tool or
JSON failures to empty finding sets. No pattern definitions are copied into
this repository or altered. The gate treats every pattern severity as blocking.

The Ruff selectors are copied without additions or removals from
[SlopCodeBench's Python metrics constants](https://github.com/SprocketLab/slop-code-bench/blob/de70a479acce7b565d2d0c772f48d7c881c15510/src/slop_code/metrics/languages/python/constants.py)
at revision `de70a479acce7b565d2d0c772f48d7c881c15510` (MIT). The locked Ruff
release supplies the individual rule catalog, and all 76 upstream selectors
are supported.

The structural adapter uses the upstream `parse_source_file`, `build_project`,
`run_rules`, and `SymbolIR` metrics over the tracked Python files. The upstream
default `trivial-wrapper` rule and high cyclomatic and cognitive complexity
counts are active. The benchmark's extreme-complexity threshold (>30) counts
the same symbols. The existing jscpd gate owns clone detection.

The optional `low-use-short-function` rule remains disabled as in upstream.
On 2026-11-29, the explicit opt-in whole-tree scan was still inside upstream's
call-site search when stopped after 307.74 seconds (5.95 GB maximum RSS).
The default structural analysis completed in 110.04 seconds (3.42 GB maximum
RSS) over 7,064 Python paths. Running the optional rule for multiple ratchet
trees cannot fit the required CI gate budget.
