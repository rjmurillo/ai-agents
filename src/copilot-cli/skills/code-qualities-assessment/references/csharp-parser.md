# C# Parser

C# dependency counting uses Tree-sitter's C# grammar, not line matching.
It counts namespace, alias, static, and global directives.
Resource declarations, comments, and strings do not add dependencies.
Directives whose target starts with the `System` namespace are reported but not scored.
That includes `global::System` and alias targets such as `using IO = System.IO;`.
`Systematic`, `Microsoft.*`, and extern-alias targets such as `Lib::System` stay scored.
The match reads the namespace, not the assembly.
NuGet packages under `System.*`, such as `System.Reactive`, are also not scored.
Tuple, array, nullable, and pointer alias targets stay scored, even `System.Int32[]`.
Generic type arguments are not read, so `using L = System.Collections.Generic.List<Xunit.Fact>;` is not scored.
Other languages and quality scores retain their existing heuristics.

Install these packages into the Python environment that runs the scanner.
System Pythons on Debian, Ubuntu, and Homebrew refuse a bare pip install (PEP 668).
Use a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install tree-sitter==0.26.1 tree-sitter-c-sharp==0.25.0
```

With uv, run `uv pip install tree-sitter==0.26.1 tree-sitter-c-sharp==0.25.0`.
Then run the scanner with that environment's Python.

The scanner imports these packages only when assessing C# source.
Missing packages, parser startup failures, and C# the grammar cannot parse exit 1 without a report.
The scanner never installs packages or falls back to regex.

## Grammar limits

The scanner pins `tree-sitter-c-sharp==0.25.0`.
Some valid C# may not parse with that grammar.
Version 0.23.5 rejected a method signature split across `#if`/`#else`/`#endif`,
C# 14 `extension(string s) { ... }` blocks, and C# 14 `c?.X = 1`.
Version 0.25.0 parses all three (checked 2026-12-23), so no case is known now.
A file the grammar cannot parse fails the scan with exit 1.
The error names the file and says the file may be valid C#.
The scanner does not guess a count for such a file.
Fix the file's syntax, or wait for a grammar release that supports the feature.

The repository can explicitly admit the parser's two dependencies through
`csharpParserDependencyAdmission` in its quality configuration.
This admission applies only to rjmurillo/ai-agents#7406's scanner transition.
The raw coupling score remains `10.0 -> 8.0`, with its regression diagnostic.
JSON retains the regression and records the scoped maintainer authorization.
Exit 0 means admitted, not a raw pass; the review adapter returns `WARN`.
Other regressions, evidence loss, and new-file threshold failures still block.
The admission becomes inactive once the comparison base includes these dependencies.
