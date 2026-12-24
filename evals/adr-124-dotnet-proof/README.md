# ADR-124 .NET declaration proof trial

A read-only trial for issue #8244. It asks whether pinned .NET reference
assemblies prove framework names in C# documentation better than the shipped
Phase 3 scanner, and whether that proof finds enough to earn a release bundle.

The protocol, corpus, cases, and targets below were committed before the
adapter was. Results are in `results/`.

## Corpus

`corpus.json` freezes C# examples at commit
`9ab622853bc4ab1b810783ca21b9c23d2c81ef5d` (2026-12-24): 27 canonical documents
with 65 fences. It lists 79 generated copies with 145 fences separately.
Each row carries a Git blob ID. The harness reads documents from blobs. The
scanner arms take their repository symbol index from the checkout.

The 65 fences sit in 24 of the 27 documents. The other 3 hold only nested C#
examples, 7 in all. The scanner reads a nested example as part of the outer
block, so no arm measured them. The corpus also leaves out
`src/claude/skills/technical-writing/references/site-profiles/aspire-dev/site-specific-rules.md`.
Its one C# fence is indented inside a list, and the scanner reads only fences that
start a line. That fence uses Aspire names.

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

## Result (2026-12-24)

The method works. It has no measured payoff. T1 to T6 pass and T7 fails, so the
decision rule says not to ship a release bundle. The full report is
`results/report.json`.

| Measure | `shipped` | `unmarked` | `proof` |
| --- | ---: | ---: | ---: |
| Invented names caught, held-out | 0 of 18 | 12 of 18 | 18 of 18 |
| Valid names preserved, held-out | 18 of 18 | 5 of 18 | 18 of 18 |
| Drift cases reported, held-out | 0 of 3 | 3 of 3 | 3 of 3 |
| Package cases reported, held-out | 0 of 4 | 4 of 4 | 4 of 4 |
| Correct decisions, dev | 18 of 43 | 25 of 43 | 43 of 43 |
| Findings, canonical documents | 0 | 382 | 76 |
| Findings, generated copies | 0 | 515 | 105 |
| Occurrences, canonical documents | 0 | 597 | 114 |
| Occurrences, generated copies | 0 | 770 | 120 |

A finding is one name in one fence, however often the fence uses it. T4 was
declared on findings. An occurrence is one whole-word use of that name in its
fence. T4 holds on both counts.

| Cost, 27 canonical documents | `unmarked` | `proof` |
| --- | ---: | ---: |
| Wall time | 5.46 s | 0.88 s |
| Peak RSS | 298,956 KiB | 118,160 KiB |

The harness measured both on one busy 48-core Linux host. Five runs there took 3.0
to 7.1 seconds for the scanner and 0.8 to 1.4 for the proof. The scanner spent 5.04
of its seconds on the repository index. Building the adapter is not in the proof
time. The `shipped` arm runs the same scan and then drops marked files, so it has
no separate cost. An earlier one-off scanner run, on a busy host, took 9.3 seconds.

### Payoff (T7)

The proof found no invented .NET name in either document set.

| Document set | Fences | Package names left | Example names left | Invented .NET names |
| --- | ---: | ---: | ---: | ---: |
| Frozen corpus, `9ab622853b` (2026-12-24) | 65 | 75 | 1 | 0 |
| Before the repairs, `d41431afe6` (2026-11-25) | 65 | 24 | 46 | 0 |

`labels.json` records the cause of each leftover name in each fence. The agent
that ran the trial wrote the labels, not a second person. The older set binds with
the `using` lines in `PAYOFF_IMPORTS`, because those examples left theirs out.

Two groups of names get no verdict:

| Names without a verdict | Current corpus | Before the repairs |
| --- | ---: | ---: |
| The receiver did not bind | 124 of 1,622 | 111 of 571 |
| Lowercase, or declared by another fence | 3 of 1,622 | 93 of 571 |

A reviewer found two invented names among the unjudged older ones: `LogInfo` on a
Microsoft.Extensions logger and `Assert.DoesNotThrow` in xUnit. Neither is in the
XML documentation of Microsoft.Extensions.Logging 10.0.9 or xUnit 2.9.3. The
November repairs removed both. Both belong to package SDKs, which ADR-124 left out
of its bundle, so the proposed bundle would have caught neither.

### Markers

22 of the 27 canonical documents carry an `external-sdk` marker.

| What proof would leave | Documents |
| --- | ---: |
| Nothing, so the marker can go | 10 |
| Package SDK names | 10 |
| One name the example made up | 1 |
| Findings in another language only | 1 |

9 of the 10 documents with package names also hold .NET names that proof
confirms, so those 9 mix framework and package SDKs. The tenth is the Aspire site
guide. The `markers` object in the report lists each document.

Four more marked source documents hold no C# fence at the corpus commit, so this
trial did not measure them. Their markers name PyYAML, python-frontmatter,
Stripe, and NextAuth. All four are package SDKs, which .NET proof cannot clear:

- `.project-toolkit/analysis/claude-code-skill-frontmatter-2026.md`
- `.project-toolkit/analysis/frontmatter-parser-build-vs-buy.md`
- `src/claude/skills/code-qualities-assessment/references/calibration-examples.md`
- `src/claude/skills/programming-advisor/references/integration-patterns.md`

Drift stays visible under proof: all 6 drift cases are reported beside
framework code. Under the shipped markers none is. At the corpus commit this
repository tracked no C# source, so no C# example here could name a repository type.

### Iterations

| Iteration | Change | Dev correct | Canonical findings | Improved |
| ---: | --- | ---: | ---: | --- |
| 0 | Bind each name with Roslyn | 42 of 43 | 82 | Start |
| 1 | An overload that cannot be chosen still proves the name exists | 43 of 43 | 79 | Yes |
| 2 | Drop document-declared types and undeclared lowercase variables | 43 of 43 | 76 | Yes |
| 3 | Parse broken fragments as script | 43 of 43 | 76 | No |
| 4 | Add the SDK's implicit usings | 43 of 43 | 78 | No |

Iterations 3 and 4 ended the climb and were removed. One more variant ran in the
same batch as iteration 4: one finding per unproven `using`. It scored 30 of 43.

Later code reviews found two adapter bugs that could hide an invented name: a
chained `?.`, and a named argument, attribute property, or pattern property. They
also found that a method inside `nameof` counted as missing. All three were fixed
after the climb ended. No score, finding, or target result changed. The
adapter now reads 5 more names, 4 current and 1 older.

## Limits

- The dev and held-out pairs share documents, and canonical findings steered the
  iterations. Held-out preservation (T2) is therefore weak evidence.
- The table scores each half of a pair alone. Both halves are right in 36 of 36
  pairs for `proof` and in 0 of 36 for `unmarked`.
- The author wrote the seeded pairs, so they measure detection, not how often
  such errors occur. T7 measures that.
- 65 fences is a small sample, and fences share documents. Zero hits does not
  give an error rate.
- No recorded run shows the T6 limit of 331,036 KiB. The recorded full scan peaked
  at 328,940 KiB. The proof is under both.
- Every document comes from this repository. The result says nothing about the
  documents of people who install the plugin.
- CI does not install the pinned SDK, so the tests that run the real adapter skip
  there. They ran on the trial host.
- The trial covers C# only. Python and TypeScript have no evidence here.

## Run it

```bash
uv run python scripts/eval/eval_dotnet_declaration_proof.py --output report.json
```

It runs on Linux only, because it needs GNU `time` and `timeout`. It also needs SDK
10.0.404 and reference pack 10.0.15 under `~/.dotnet` (`--dotnet-root` changes
that), and the corpus commits in local Git history. The report records SHA-256
digests of the tools, the reference pack, the adapter, and the scanner. Exit 1 means a target
missed, which is the recorded result.

To look for new inventions, refresh the corpus first:

1. Pick a commit. Set `corpus_commit` in `corpus.json` to it.
2. List each document with a C# fence, its `git rev-parse <commit>:<path>` blob ID,
   and its fence count.
3. Update the fence line of each case in `cases.json` that moved.
4. Run the harness. It exits 2 and names each leftover without a cause.
5. Check each name against its SDK, then add its cause to `labels.json`.
