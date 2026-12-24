# EUREKA: a proof that scores 43 of 43 can still be the wrong thing to ship

## Question

ADR-124 proposed a pinned .NET declaration bundle so doc accuracy could catch invented framework names. Should it ship once the proof works?

## Conventional answer

Yes. The shipped scanner decided 25 of 43 dev cases with its markers off. Roslyn against pinned reference assemblies decided 43 of 43. A better detector should replace a worse one.

## First-principles position

Seeded cases measure whether a detector can see an error. They say nothing about how often the error happens. A release bundle costs hosting, refresh, provisioning, and rollback on every platform, so it needs a real error to catch.

## Evidence

- Issue #8244 trial, `evals/adr-124-dotnet-proof/`, 2026-12-24.
- 0 invented .NET names in 65 current C# fences at `9ab622853b` (2026-12-24).
- 0 in the 65 fences from before the document repairs at `d41431afe6` (2026-11-25), with 111 of 571 names unjudged.
- Two invented names did exist in the older documents, `LogInfo` (Microsoft.Extensions.Logging) and `Assert.DoesNotThrow` (xUnit). Both are package names, which the proposal excluded.
- The scanner's 382 findings with markers off fell to 76 under proof. All 76 were package SDK names or one example name.

## Decision

An agent recorded ADR-124 as rejected. The owner has not ratified it and can reopen it. Keep the scanner and its `external-sdk` markers. Keep the trial as a rerunnable check.

## Consequence

In this trial the payoff target, declared beside the accuracy targets, was the only one that failed. Without it the scores alone argued for shipping. The hits in documents nobody seeded held no invented name. A reviewer found the only two known inventions by hand, among names the proof left unjudged. Both were package names, outside the proposed scope.
