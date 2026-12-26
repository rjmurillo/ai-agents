# Decision: turn the MSBuild server off before you trust `dotnet build -check`

## Question

How should the .NET API reference tell a reader to run the .NET SDK 11 build checks and package validation?

## Conventional answer

- Microsoft Learn (`docs/core/whats-new/dotnet-9/sdk.md`, dotnet/docs `25862682b8bb`, 2026-12-23): add `/check` to any command that runs MSBuild, and it runs all configured build checks.
- The BuildCheck rule list (`documentation/specs/BuildCheck/Codes.md`, dotnet/msbuild `a7b6af355f10`, 2026-12-23): BC0303 is available from SDK 11.0.100.
- Package validation compares the package with a baseline and fails on a binary break. Microsoft's library change rules call an added `union` case a binary and source break.

## What the measurement showed

SDK 11.0.100, Linux, 2026-12-26, one small class library with an undefined property, an environment-variable property, and an `Exec` task that calls `dotnet msbuild`:

| Setup | `BC` codes reported |
|---|---|
| Server on (SDK 11 default), first build after `dotnet build-server shutdown`, `-check` | BC0103, BC0201, BC0302 |
| Server on, each later build with `-check` | none, exit 0 |
| Server off (`DOTNET_CLI_USE_MSBUILD_SERVER=false` or `MSBUILDUSESERVER=0`), `-check` | BC0103, BC0201, BC0302 every time |
| SDK 10.0.405, `-check` | BC0103, BC0201, BC0302 |

- `Microsoft.Build.dll` in SDK 11.0.100 holds BC0101 to BC0108, BC0201 to BC0203, BC0301, and BC0302. It does not hold BC0303.
- `dotnet pack` with `EnablePackageValidation` and default settings passed a package whose `union` gained a case and whose `closed` class gained a subclass. A caller compiled against the older library then threw `SwitchExpressionException`. Removing a case did fail, with CP0002. `EnableStrictModeForBaselineValidation=true` failed both additions (CP0002, CP0001).
- A `switch` statement skipped the new `union` case with no exception and no rebuild warning.

Limits: one project, one operating system, one SDK 11 release. The cause inside MSBuild is not known.

## Decision

The `software-engineering-library` skill's `references/dotnet-api-design.md` and the `build` skill's `references/rule-csharp.md` tell the reader to turn the server off for `-check`, to check that the SDK has a rule, and to review `union` and `closed` changes by hand. Repeat the measurement on a later SDK before you remove that advice.
