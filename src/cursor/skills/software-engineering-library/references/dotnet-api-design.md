# .NET API Design and Review

Use this reference to design or review the public surface of a .NET library: what other assemblies can see and call. It distills the .NET Framework Design Guidelines, the dotnet/runtime compatibility rules, and the dotnet/runtime API review process.

The sharpest lens is reversibility. A public member is cheap to change before it ships and expensive for every release after. Spend review effort on what you cannot take back.

## When It Applies

Apply it when both are true:

- The member is externally visible: `public`, `protected`, or `protected internal` on a visible type.
- Code you do not control, or do not rebuild together with this library, calls it. A NuGet package and a shared SDK qualify.

Skip it for `internal` and `private` code, for an application nobody references, and for test code. There, follow the `build` skill's C# rules if that skill is installed, and the repository's `.editorconfig`. The naming rules here do not govern private fields, so `_camelCase` stays correct.

For an HTTP contract, use `rest-api-design.md` beside this file.

## Precedence

When two rules pull apart, the higher one wins:

1. Compatibility of a surface that already shipped.
2. The repository's own documented API rules and review gate.
3. Consistency with the neighboring types in the same library.
4. The guidelines below.

So never rename a shipped member to satisfy a naming rule. Record the inconsistency, or add the better name and mark the old one `[Obsolete]` with a message that names the replacement.

## Design Process

1. **Write the calling code first.** Pick the top two or three scenarios. Write the code you want a caller to write, before any type exists. If a main scenario needs several objects wired together, redesign.
2. **Name the entry point.** Give the name a caller will type first to the type that starts the main scenario, not to a base class.
3. **Derive the surface from those samples.** Every public member must serve a written scenario, override a base member, or implement an interface. Make the rest `internal`. Making a member public later is compatible. Removing one is not.
4. **Test each abstraction.** Ship an interface or abstract class only with at least one implementation and at least one API that consumes it. Several of each is better evidence.
5. **Walk the checklist below**, then the compatibility section if anything shipped before.
6. **Show the surface as signatures.** Reviewers judge a list of signatures plus the scenario samples faster than an implementation diff.

## Let Tools Check the Mechanical Rules

Most of these analyzer rules are off by default in .NET 10 and .NET 11. A clean build does not mean the surface was checked. Enable them in the library's `.editorconfig`, for example `dotnet_diagnostic.CA1002.severity = warning`. Then do not spend review comments on what already fails the build.

| Concern | Analyzer rules |
|---|---|
| Suffixes, keywords, type names in identifiers | CA1710, CA1711, CA1716, CA1720 |
| Property and `Get` method with the same name, type and namespace with the same name | CA1721, CA1724 |
| Parameter name differs from the base declaration | CA1725 |
| Visible fields, write-only properties, settable collections, arrays from properties | CA1051, CA2211, CA1044, CA2227, CA1819 |
| `List<T>` in a visible signature | CA1002 |
| Visible nested types, empty interfaces, public constructors on abstract types | CA1034, CA1040, CA1012 |
| Enum zero value, missing `[Flags]`, duplicate values | CA1008, CA1027, CA1069 |
| `out` and `ref` parameters | CA1021, CA1045 |
| Argument validation and argument exceptions | CA1062, CA2208 |
| Reserved exception types, throwing from unexpected members | CA2201, CA1065 |
| Dispose pattern, virtual calls in constructors | CA1063, CA2214 |
| Value type equality | CA1815, CA1066, CA2231 |
| `CancellationToken` position | CA1068 |

For a library that ships as a package, package validation compares the build with the last release and fails on a binary break:

```xml
<PropertyGroup>
  <EnablePackageValidation>true</EnablePackageValidation>
  <PackageValidationBaselineVersion>1.0.0</PackageValidationBaselineVersion>
  <ApiCompatEnableRuleCannotChangeParameterName>true</ApiCompatEnableRuleCannotChangeParameterName>
</PropertyGroup>
```

It runs after `Pack`, so a build alone does not exercise it. The parameter name rule is off by default, so without the last property a renamed parameter passes. The tool compares API shape. It cannot see a behavioral break.

With default settings it also misses a new case in a closed set. On SDK 11.0.100 it passed a package whose `union` gained a case, and one whose `closed` class gained a subclass. Check both by hand, or set `EnableStrictModeForBaselineValidation` to `true`. Strict mode fails on both. It also fails on every ordinary addition, and on a changed assembly version (CP0003) unless `AssemblyVersion` stays the same.

A library that ships without a package uses assembly validation instead. Reference `Microsoft.DotNet.ApiCompat.Task`, set `ApiCompatValidateAssemblies` to `true`, and point `ApiCompatContractAssembly` at the last released assembly. The `Microsoft.DotNet.ApiCompat.Tool` global tool makes the same comparison outside the build.

From SDK 11, `dotnet pack` warns with NU5052 when a package ID uses characters outside ASCII letters, digits, `.`, `-`, and `_`. Settle the ID before the first release, because a rename means a new package.

### Check the build files

A library's project file decides what ships. BuildCheck, part of MSBuild since the .NET 9 SDK, reviews that file. It reports `BC` codes and says nothing about the API. Set the environment variable `DOTNET_CLI_USE_MSBUILD_SERVER=false`, then run:

```bash
dotnet build -check
```

- **It runs only with `-check`.** A plain build reports no `BC` code. Most rules report warnings, so CI passes. Set `severity = error` for each rule that must fail CI, or add `-warnaserror` if the build has no other warnings.
- **Turn the MSBuild server off, as above.** SDK 11 turns it on by default. On SDK 11.0.100, `-check` reported problems only in the first build after the server started. Every later build passed with the same problems in place.
- **Set severity in `.editorconfig`**, under `[*.csproj]`, for example `build_check.BC0203.severity = warning`.
- **Do not count on it for `.props` and `.targets` files.** By default, the rules about properties cover the project file only. BC0202 also reports an early read elsewhere, but only of a property that the project file defines later. To find undefined properties in imports, set `build_check.BC0201.scope = work_tree_imports` and the same scope for BC0202. On SDK 11.0.100, BC0201 alone has no effect. A file that the package ships but the project does not import is never read. Test that file from a project that consumes the package.
- **Check that your SDK has the rule.** The rule list says BC0303 is available from SDK 11.0.100, but that SDK does not contain it.

## Judgment Checklist

These need a reader. Ask each question about each new visible member.

### Types

- Is a `struct` really a value? Expect all four: a single logical value, under about 16 bytes, immutable, rarely boxed. Otherwise use a class. An all-zero instance must be valid, because callers can always create one.
- Class or interface? A class can gain a member later. An interface that shipped cannot gain an abstract member without breaking implementers. Choose an interface when value types must take part, or when implementers already have a base class.
- Is an enum a closed set? Do not use one for an open set, such as operating system versions or values that callers define. A new value in a later release is normal, but the compatibility table still applies. Leave out reserved values and sentinels such as `LastValue`.
- Is a C# 15 `union` or `closed` class final? Callers write a `switch` with no default, so a later case breaks them. Use one only when the set can never grow, such as success or failure.
- Is a static class one concept, or a bucket of leftovers?
- Does the type name collide with a common one, such as `Element`, `Node`, `Log`, or `Message`?

### Members

- Property or method? Use a method when the call is expensive, has a visible side effect, returns a different result each time, or returns a copied array.
- Do property setters work in any order? Does a setter that throws keep the old value?
- Do constructors only capture parameters? Move real work to a method or a factory.
- Do overloads agree on parameter names and positions? Does the short overload call the long one, with only the long one virtual?
- Would two booleans in a row read as `true, false` at the call site? Use an enum.
- Is the parameter the least derived type that works, such as `IEnumerable<T>`?
- Does a collection member return an empty collection, never `null`?
- Does an operator overload do only what a reader expects from a built-in type? An implicit conversion must never throw or lose data.
- Does an extension method on a type you do not own earn its place in every caller's completion list?

### Extensibility

- Does each `virtual` member have a named scenario? It is a permanent contract about when you call it and what an override may do. Prefer a public nonvirtual member that calls a `protected virtual` one.
- Are `protected` members reviewed as public? On an unsealed class they are.
- Does a callback run caller code while you hold a lock or a half-updated state?

### Errors

- Do failures throw, instead of returning an error code? Do not add a parameter that selects whether to throw.
- Is failure common in normal use? Add a `Try` method that returns `bool`, and keep the throwing member beside it.
- Is the exception the most specific standard type? Bad argument: an `ArgumentException` subtype with `ParamName` set. Wrong state: `InvalidOperationException`. Add a custom type only when a caller will catch it and act differently.
- Can a caller ever see `NullReferenceException` or `IndexOutOfRangeException`? That is a missing argument check.
- Are the exceptions documented? They are part of the contract.

### Disposal

- Does the type own a disposable? Then it is `IDisposable`. A sealed type needs only `Dispose`. An unsealed one needs `protected virtual void Dispose(bool)`, with a nonvirtual `Dispose()` that calls it and then `GC.SuppressFinalize(this)`. If a base class already has the pattern, only override `Dispose(bool)`.
- Is there a finalizer? Replace it with a `SafeHandle` where you can.

## Compatibility of a Shipped Surface

A break has one of three kinds. Name the kind in the finding.

- **Binary**: an assembly compiled earlier fails at run time, for example with `MissingMethodException`.
- **Source**: a caller fails to compile, or binds to a different overload, after a rebuild.
- **Behavioral**: it compiles and runs, and the result differs. No signature tool reports this.

These changes look safe and are not:

| Change | Why it breaks |
|---|---|
| Add an optional parameter to an existing method | The signature changes. Compiled callers fail. Add an overload. |
| Change a default argument value | Compiled callers keep the old value until they rebuild. |
| Rename a parameter, even its case | Breaks named arguments and `dynamic` callers. |
| Add an abstract member to an interface or an inheritable abstract class | Every outside implementer fails. |
| Add a default interface method | Allowed with care. It can conflict with another default, and a struct implementer runs it on a boxed copy. A `ref struct` implementer cannot use the default, so it stops compiling until it implements the member. |
| Add an overload that captures existing calls, or makes them ambiguous | A rebuild binds to the new overload, or fails with CS0121. If the new overload only adds optional parameters to the old one, move the old defaults to it. Otherwise keep them. |
| Add the first explicit constructor to a class, without also declaring a parameterless one (public, or protected on an abstract class) | The implicit parameterless constructor disappears. |
| Add a case to a `union`, or a direct subclass to a `closed` class | A compiled `switch` expression throws `SwitchExpressionException` on the new case, and a rebuild warns with CS8509. A `switch` statement skips the new case with no exception and no warning. |
| Remove a case from a `union` | The constructor for that case disappears. |
| Add `closed` to a shipped class | Direct subclasses in other assemblies stop compiling. The class also becomes abstract, so `new` fails. |
| Change an enum member value or a public `const` | Compiled callers hold the old number. |
| Seal a type that has an accessible constructor, seal a member, or remove `virtual` | Existing derived types fail. |
| Add `virtual` to a shipped member | Compiled callers can hold a nonvirtual call that skips the override. |
| Narrow accepted input, or widen a returned range | Behavioral. |
| Throw a new exception type for input that worked, or reorder events | Behavioral. A more derived exception than before is allowed. |
| Add an instance field to a struct that has no nonpublic fields (none at all, or only public ones), or change `struct` to `class` | Definite assignment and layout change. |
| Add the first reference-type field, `ref` field, or field of a type parameter without the `unmanaged` constraint to any struct, directly or through a nested struct | The struct can stop being `unmanaged`. Then `where T : unmanaged` and `stackalloc` stop compiling, and a pointer to it gives only warning CS8500. |

Safe in general: a new type whose simple name does not match a type in another namespace that callers import (a new `Lib.Timer` makes `Timer` ambiguous beside `System.Threading`, error CS0104), a new nonabstract member on a class if it is not `required` (every `new` then fails with CS9035) and no existing call binds to it or becomes ambiguous, a wider accepted range on a nonvirtual member, a more derived runtime type behind the same declared type, a faster implementation, and different exception message text.

When a break is worth it, state who it affects and offer a path: a new API beside the old one, `[Obsolete]` for at least one release, an opt-in switch for a behavioral change, and a major version for the package.

## Where the Published Text Is Dated

The Microsoft Learn pages excerpt the second edition (2008) and say that parts may be out of date. The third edition revises the book. This reference did not check the third edition's text, so do not cite it for a rule below. The left column is the published rule. The right column is this library's advice, not a guideline quote.

| Published rule | Advice today |
|---|---|
| Return `Collection<T>` or `ReadOnlyCollection<T>`, never `List<T>` | Still keep `List<T>` out of signatures. `IReadOnlyList<T>` arrived after 2008 and is a sound return type. Match the neighboring API. |
| Overloads, not default arguments | Defaults are normal in C#-first libraries, mainly for a trailing `CancellationToken`. The compatibility rows above still apply. |
| Prefer events over callbacks | Events suit components. For a single required response, take a `Func<...>` or `Action<...>`. |
| Do not seal without a good reason. Failing to imagine a subclass does not count as one | A deliberate departure, not an update. Unsealing later is compatible, and sealing later is not, so a new type can start sealed. Follow the library's convention if it has one, and never seal a shipped type that callers can derive from. |
| No parameterless constructor on a struct | C# 10 allows one. `default(T)` and array elements still skip it, so the all-zero state must be valid. |

The second edition predates nullable reference types, `async` methods, and `Span<T>`. For those, use the `build` skill's C# rules, or the Microsoft Learn C# documentation when that skill is not installed. For `union` and `closed`, use the C# 15 page listed under Source. A nullable annotation on a visible member is part of the contract.

## Reviewing a Change

1. Read the visible surface diff first: added, changed, and removed signatures. Read the implementation second.
2. For each member, decide whether it shipped in a stable release. That sets the severity. A prerelease API can still change, but tell its users.
3. Check the scenario samples. If none exist, write one call per new member yourself and see if it reads well.
4. Report each finding with the signature, the rule, and the caller code that suffers.

| Situation | Severity |
|---|---|
| An unannounced binary, source, or behavioral break of a shipped surface | Blocks the merge |
| A new visible member with a design problem that a later fix would break | Fix before it ships. This is the last cheap moment. |
| A new visible member that no scenario, override, or interface needs | Make it `internal` |
| A shipped member that violates a guideline | Note it. Do not change it. |
| Anything an enabled analyzer already fails the build on | No comment |

The guidelines use four strengths: Do, Consider, Avoid, and Do not. Breaking one is allowed for a clear and stated reason. Ask for the reason before you ask for the change.

### Governed repositories

Some repositories approve the API before the code. In dotnet/runtime, the proposal is an issue with a sketch of the API and usage samples. The API moves through `api-suggestion`, `api-ready-for-review`, and `api-approved`, and a pull request before approval is not wanted. Look for such a gate in the contribution guide. If one exists and the API is not approved yet, write the proposal, not the implementation.

## Quick Self-Review

- Did you write calling code before you wrote types?
- Does every visible member serve a written scenario?
- Are the analyzer rules enabled, or did you check their rows by hand?
- Did you classify each change to a shipped member as binary, source, behavioral, or safe?
- Did package validation run through `Pack`, or assembly validation if the library ships without a package? If an earlier version shipped, was that version the baseline?
- If the project builds with the .NET 9 SDK or later, did a build with `-check` run clean, with the MSBuild server off? On an older SDK, did you review the project file by hand?
- Did you leave shipped names alone?

If any answer is "no" or "not sure," fix it before the surface ships.

## Source

This is a distillation in this repository's own words, not a copy.

- [Framework design guidelines](https://learn.microsoft.com/dotnet/standard/design-guidelines/), read from `dotnet/docs` at commit 25862682b8bbf636580ab70f6b28eb39bac8b08a (2026-12-23), CC BY 4.0. Most pages reprint, by permission of Pearson Education, parts of Krzysztof Cwalina and Brad Abrams, _Framework Design Guidelines: Conventions, Idioms, and Patterns for Reusable .NET Libraries_, 2nd Edition (Addison-Wesley, 2008).
- The current book is the [3rd Edition](https://www.informit.com/store/framework-design-guidelines-conventions-idioms-and-9780135896464) by Krzysztof Cwalina, Jeremy Barton, and Brad Abrams. Buy it for the full rules and the designers' annotations.
- [Library guidance](https://learn.microsoft.com/dotnet/standard/library-guidance/), [code quality rules](https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/), and [package validation](https://learn.microsoft.com/dotnet/fundamentals/apicompat/package-validation/overview), same commit.
- [Library change rules](https://learn.microsoft.com/dotnet/core/compatibility/library-change-rules), [C# 15](https://learn.microsoft.com/dotnet/csharp/whats-new/csharp-15), and [the .NET 11 SDK](https://learn.microsoft.com/dotnet/core/whats-new/dotnet-11/sdk), same commit.
- [BuildCheck rule list](https://github.com/dotnet/msbuild/blob/main/documentation/specs/BuildCheck/Codes.md), from `dotnet/msbuild` at commit a7b6af355f101427db71fe56264a6663444654b2 (2026-12-23), MIT.
- Statements about what SDK 11.0.100 does were measured with that SDK on Linux on 2026-12-26. A later SDK can differ, so repeat the check.
- `dotnet/runtime` documents at commit 923a5eb6078868b2f311649d36b88fc83b73862d (2026-12-25), MIT: `docs/coding-guidelines/framework-design-guidelines-digest.md`, `docs/coding-guidelines/breaking-changes.md`, `docs/coding-guidelines/breaking-change-rules.md`, and `docs/project/api-review-process.md`.
