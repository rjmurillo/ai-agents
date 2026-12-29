# PowerShell Parser

PowerShell dependency counting uses PowerShell's own parser, not line matching.
The scanner runs `pwsh` and reads the syntax tree it returns.
PowerShell parsing adds no Python package.
Other parsed languages still need their own packages; see their parser references.

## What counts

Each of these statements is one dependency:

- An `Import-Module` or `ipmo` call, including `& Import-Module` and `Microsoft.PowerShell.Core\Import-Module`.
- A `using module`, `using namespace`, or `using assembly` statement.
- A `#Requires` line that PowerShell reads as naming modules, including the `-Module` and `-M` abbreviations.

Strings, here-strings, and ordinary comments do not count.
Other `#Requires` lines, such as `-Version` or `-PSEdition`, do not count.
PowerShell files get coupling and non-redundancy scores.
Cohesion, encapsulation, and testability are not scored for PowerShell.

## Requirement

Install PowerShell 7 or later and put `pwsh` on PATH.
Windows PowerShell 5.1 (`powershell.exe`) is not used.

## How it runs

The scanner starts one `pwsh` process per PowerShell file, with a 60 second timeout.
Each call costs about 0.65 seconds on a warm Linux machine.
The scanner removes one leading UTF-8 byte order mark (BOM) before parsing
and before it filters line comments for scoring.
The source goes to `pwsh` on stdin as base64 text, never on the command line.
`pwsh` runs in an empty temporary directory.

PowerShell resolves `using module` and `using assembly` targets while it parses.
It reads local files, searches `PSModulePath`, and on Windows opens a network share for a UNC path.
Every public PowerShell parse and tokenize API does this.
A `configuration` block also loads DSC resources for `Import-DscResource` while it parses.
So before `pwsh` sees the source, the scanner rewrites every `using` in the text to `__ptk_using__`.
That includes text inside names, so `$using:x` becomes `$__ptk_using__:x`.
It rewrites every `configuration` to `__ptk_configuration__` the same way, so `Get-Configuration` changes too.
Those rewritten names still parse and count nothing.
Both rewrites ignore case, and they also catch Unicode lookalikes such as `uſing`.
No `using` statement or `configuration` block reaches the parser.
The rewrite keeps line numbers.
The parser sees each statement as a command named `__ptk_using__`, and the scanner counts those.
It then blanks those statements and any `;` that ends them, keeping newlines, and parses again.
That keeps a `[CmdletBinding()] param()` block after them legal, and the second parse supplies the syntax errors.
A class that names a type a `using` statement would have imported reports `TypeNotFound`.
That is a type lookup, not a syntax error, so it does not fail the scan.

The scanner finds `pwsh` only in absolute PATH entries.
It searches each entry in order and skips a `pwsh` inside the scanned directory.
On Windows it looks only for `pwsh.exe`, so a `pwsh.cmd` shim never runs.

## Failures

These stop the scan with exit 1 and no report:

- `pwsh` is not on an absolute PATH entry, or it cannot start.
  A .NET global tool shim needs `DOTNET_ROOT` to find its runtime. Without it the message names `DOTNET_ROOT`.
- `pwsh` is older than PowerShell 7.
- `pwsh` times out, exits non-zero, or returns output the scanner cannot read.
- A `using` statement PowerShell rejects: no kind or name, an unknown kind, a variable name, extra words,
  or a place after another statement. The rewrite hides these errors, so the scanner checks them itself.
- PowerShell reports a syntax error in the file. The message names the file and line.

The scanner never guesses a count and never falls back to regex.

## Limits

- A module manifest's `RequiredModules` and `NestedModules` keys in a `.psd1` file are not counted.
- The scanner reads files as UTF-8. A UTF-16 file cannot be read, as for every other language.

## Why not Tree-sitter

This scanner first tried `tree-sitter-powershell==0.26.4`.
On 2026-11-18 that grammar marked 8 of 63 valid files with error nodes.
The files were the deduplicated modules shipped with pwsh 7.6.10.
`Export-ModuleMember -Function Get-A, Set-B` is one form it rejects.
The grammar also has no node for `using` statements or `#Requires`.
The maintainer then chose PowerShell's own parser, which reported 0 errors on the same files.
