# ADR-124 .NET declaration proof trial

A read-only trial for issue #8244. It asks whether pinned .NET reference
assemblies prove framework names in C# documentation better than the shipped
Phase 3 scanner, and whether that proof finds enough to earn a release bundle.

The protocol, corpus, cases, and targets below were committed before the
adapter existed. Results are in `results/`.

## Corpus

`corpus.json` freezes C# examples at commit
`9ab622853bc4ab1b810783ca21b9c23d2c81ef5d` (2026-12-24): 27 canonical documents
with 65 fences. It lists 79 generated copies with 145 fences separately.
Each row carries a Git blob ID. The harness reads blobs, not the working tree.

## Cases

`cases.json` holds three groups. Odd case numbers are `dev`. Even numbers are
`heldout`. Only `dev` scores may steer adapter changes.

| Group | Count | A correct result |
| --- | ---: | --- |
| `pairs` | 36 | The invented name is a finding, and the valid name it replaced is not. |
| `drift` | 6 | A made-up repository symbol beside framework code is a finding. |
| `packages` | 8 | A package SDK name outside the reference pack stays a finding. |

Each pair changes one name in one corpus fence. The label does not come from
the adapter: `doc_id` names the valid symbol in the XML documentation of the
reference pack, and the invented name has no ID there.

## Arms

Every arm sees the same fences and the same cases.

| Arm | What runs |
| --- | --- |
| `shipped` | The current scanner with `external-sdk` markers honored. |
| `unmarked` | The current scanner with marker suppression off. |
| `proof` | Roslyn binding against the pinned reference pack, markers ignored. |

`proof` uses `Microsoft.NETCore.App.Ref` 10.0.15 and Roslyn from SDK 10.0.404.
It downloads, restores, and changes nothing outside a temporary directory.

## Targets

| ID | Measure | Target |
| --- | --- | --- |
| T1 | Invented names caught, held-out pairs | at least 90% |
| T2 | Valid names preserved, held-out pairs | at least 97% |
| T3 | Drift and package cases still reported, held-out | 100% |
| T4 | C# findings left in canonical documents | at most half of `unmarked` |
| T5 | Proof wall time on the canonical corpus | at most 10 seconds |
| T6 | Proof peak RSS | at most 331,036 KiB, the full scan's own peak |
| T7 | Invented .NET names found in documents nobody seeded | at least 1 |

T7 is the payoff test. It reads the frozen corpus and the documents at
`d41431afe620e04d49573efa36ae7400d6bd5944` (2026-11-25), the parent of the
commit that repaired them. A person must confirm each hit.

## Decision rule

Declared before any proof run:

- T1, T2, or T3 fails: reject declaration proof.
- They pass and T7 fails: the method works and has no measured payoff. Do not
  ship a release bundle.
- All pass: narrow the ADR to .NET and take it to the panel.

## Iteration rule

An iteration improves when the count of correct `dev` decisions rises. It also
improves when that count holds and canonical findings fall. Work stops after two
iterations in a row without improvement. The held-out split is scored for every
iteration and is not used to choose one.
