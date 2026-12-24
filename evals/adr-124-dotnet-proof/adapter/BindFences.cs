// Binds each C# fence against one reference pack and reports what every name resolves to.
// Usage: BindFences <reference-directory> <fences.json> [namespace-to-import ...] > names.json
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

var references = Directory.GetFiles(args[0], "*.dll").Order(StringComparer.Ordinal)
    .Select(path => (MetadataReference)MetadataReference.CreateFromFile(path)).ToArray();
var fences = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(args[1]))!;
var report = fences.ToDictionary(fence => fence.Key, fence => FenceBinder.Bind(fence.Value, args[2..], references));
Console.Out.Write(JsonSerializer.Serialize(report));

internal sealed record BoundName(string name, int line, string kind, string? symbol);

internal static class FenceBinder
{
    public static List<BoundName> Bind(string code, string[] imports, MetadataReference[] references)
    {
        var parse = new CSharpParseOptions(LanguageVersion.Latest);
        var tree = CSharpSyntaxTree.ParseText(code, parse);
        var options = new CSharpCompilationOptions(OutputKind.ConsoleApplication, allowUnsafe: true);
        var globals = CSharpSyntaxTree.ParseText(string.Concat(imports.Select(name => $"global using {name};\n")), parse);
        var model = CSharpCompilation.Create("fence", [globals, tree], references, options).GetSemanticModel(tree);
        return tree.GetRoot().DescendantNodes().OfType<SimpleNameSyntax>()
            .Where(IsReference)
            .Select(name => Classify(name, model))
            .ToList();
    }

    private static bool IsReference(SimpleNameSyntax name) =>
        !name.IsMissing
        && name.Identifier.ValueText is not ("var" or "nameof" or "_" or "notnull" or "unmanaged" or "args")
        && name.Parent is not (NameEqualsSyntax or NameColonSyntax);

    private static BoundName Classify(SimpleNameSyntax name, SemanticModel model)
    {
        var info = model.GetSymbolInfo(name);
        // An argument of an unknown type stops overload choice, not the proof that the name exists.
        var symbol = info.Symbol ?? (info.CandidateReason == CandidateReason.OverloadResolutionFailure
            ? info.CandidateSymbols[0]
            : null);
        var (kind, bound) = symbol is not null and not IErrorTypeSymbol
            ? (IsLocal(symbol) ? "local" : "proven", symbol)
            : (Unbound(name, model), null);
        var line = name.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
        return new(name.Identifier.ValueText, line, kind, bound?.GetDocumentationCommentId());
    }

    // "missing": the receiver bound and has no such member. "dependent": the receiver itself
    // did not bind, so its own finding covers this name. "unresolved": a bare unknown name.
    private static string Unbound(SimpleNameSyntax name, SemanticModel model)
    {
        var receiver = Receiver(name);
        if (receiver is null)
            return "unresolved";

        var info = model.GetSymbolInfo(receiver);
        var type = model.GetTypeInfo(receiver).Type;
        var known = info.Symbol is INamespaceSymbol || type is not (null or IErrorTypeSymbol);
        return known ? "missing" : "dependent";
    }

    private static ExpressionSyntax? Receiver(SimpleNameSyntax name) => name.Parent switch
    {
        MemberAccessExpressionSyntax access when access.Name == name => access.Expression,
        QualifiedNameSyntax qualified when qualified.Right == name => qualified.Left,
        MemberBindingExpressionSyntax => name.Ancestors().OfType<ConditionalAccessExpressionSyntax>()
            .First().Expression,
        AssignmentExpressionSyntax { Parent: InitializerExpressionSyntax { Parent: BaseObjectCreationExpressionSyntax creation } } assignment
            when assignment.Left == name => creation,
        _ => null,
    };

    private static bool IsLocal(ISymbol symbol) =>
        symbol is not INamespaceSymbol && symbol.OriginalDefinition.Locations.Any(place => place.IsInSource)
        || symbol.ContainingAssembly?.Name == "fence";
}
