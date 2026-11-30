# Open Brain competitive research snapshot

As of 2026-11-29. Decision: specify the smallest bespoke second-brain MCP that lets the fleet use shared knowledge independently of Hermes. Methods: PM pack 0.86 `market-landscape-scan`, `competitive-research-snapshot`, `competitive-analysis-process`, and `positioning-statement`. Facts below come from public primary sources and the fleet inventory. Inferences are design judgments. Assumptions need testing.

Richard subsequently directed an OKF-first product with standalone Markdown storage and optional Hindsight and Obsidian integrations. The updated decision and comparative evidence are in the [OKF-first product requirements](../specs/PRD-second-brain-okf.md). The store-proxy recommendations below record the earlier decision.

## 1. Scope

Open Brain (OB1) is Richard's reference product. The comparison covers shared personal memory for AI clients, agent memory backends, and local knowledge vaults. It excludes general-purpose notes apps, unrelated chat interfaces, and commercial market sizing. GitHub counts are dated attention signals. Active installations, customer retention, revenue, and market share are unknown.

## 2. Competitor snapshots

### Open Brain (OB1)

- **Positioning (fact).** A personal thinking infrastructure layer that connects any AI client to one persistent memory. Its setup guide uses Supabase, OpenRouter and a capture channel. [README](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/README.md#L5-L20), [setup guide](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/docs/01-getting-started.md).
- **Relevant capability (fact).** The core server has `search_thoughts`, `list_thoughts`, `thought_stats`, `capture_thought`, and read-only `search` and `fetch` tools. Search embeds the query and matches thoughts; capture embeds and extracts metadata; recent browsing filters by type, topic, person or time. The server uses remote Streamable HTTP and one access key. [Core source](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts#L107-L170), [source](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts#L211-L232), [source](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts#L289-L314), [source](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts#L365-L459), [transport](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts#L598-L643).
- **Likely strength (inference, high confidence).** A clear consumer product promise, simple MCP vocabulary and extensible recipes. The pinned tree contains 51 recipe, 16 schema, 6 extension and 5 primitive directories, excluding templates. Examples include Obsidian import, automatic capture, provenance chains, agent memory and derived thoughts. [Catalog](https://github.com/NateBJones-Projects/OB1/tree/238df6cefd307745d1fe49d10b96797903bf25ac), [Obsidian import](https://github.com/NateBJones-Projects/OB1/tree/238df6cefd307745d1fe49d10b96797903bf25ac/recipes/obsidian-vault-import), [provenance](https://github.com/NateBJones-Projects/OB1/tree/238df6cefd307745d1fe49d10b96797903bf25ac/recipes/provenance-chains).
- **Likely weakness (inference, medium confidence).** An additional database and embedding gateway would duplicate the fleet's stores. Extension accumulation increases tool context; one-key multi-agent identity and connector interoperability remain reported problem areas. [Issue 36](https://github.com/NateBJones-Projects/OB1/issues/36), [issue 256](https://github.com/NateBJones-Projects/OB1/issues/256), [issue 340](https://github.com/NateBJones-Projects/OB1/issues/340).
- **Evidence and licensing (fact).** Source pinned to `238df6cefd307745d1fe49d10b96797903bf25ac`; repository metadata returned 4,786 stars, 898 forks, 236 open issues and PRs combined, and no release entries on 2026-11-29. The license file identifies FSL-1.1-MIT. Use the product concept and independent implementation. [Repository API](https://api.github.com/repos/NateBJones-Projects/OB1), [license](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/LICENSE.md).

### Hindsight

- **Positioning (fact).** Agent memory engine for learning through retain, recall, and reflect; offers self-hosted and hosted use. [Upstream README](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/README.md).
- **Relevant capability (fact).** The deployed API 1.2.1 has explicit banks, extracted fact types, source document IDs, memory reflection and async operation identity. Its full MCP has 39 tools. Live vault read and semantic recall succeeded. See the [second-brain spec inventory](../specs/SPEC-second-brain-mcp.md#inventory-and-evidence-of-record).
- **Likely strength (inference, high confidence).** The fleet already owns and uses this store. Reuse its identity, extraction, provenance, reflection and storage instead of introducing parallel persistence or another embedding gateway.
- **Likely weakness (inference, high confidence for this deployment).** Optional bank parameters, broad tool catalog, retention restrictions delegated to clients, and observed search latency make the primitive interface a poor direct product contract for this fleet.
- **Momentum (fact).** 64,142 stars, 7,421 forks, 175 open issues/PRs combined on the observation date. [Repository API](https://api.github.com/repos/vectorize-io/hindsight).

### Mem0

- **Positioning (fact).** Developer memory infrastructure for AI assistants and agents, with user/session/agent memory and adaptive personalization. [README](https://github.com/mem0ai/mem0/blob/cae3d8cda89437863e047a311688d7f44cceef60/README.md).
- **Relevant capability (fact).** Provides a programmable memory layer that can serve personal histories and application context; offers a separate service and open-source deployment.
- **Likely strength (inference, medium confidence).** Strong incumbent attention and a focused developer integration story.
- **Likely weakness for this decision (inference, high confidence).** Adoption would require replacing or duplicating Hindsight persistence and adapting the existing vault mirror. The task does not require a backend migration.
- **Momentum (fact).** 69,633 stars, 8,294 forks, 1,031 open issues/PRs combined. [Repository API](https://api.github.com/repos/mem0ai/mem0).

### Graphiti

- **Positioning (fact).** A framework for building temporal context graphs for evolving entities, relationships and facts. [README](https://github.com/getzep/graphiti/blob/343a7bb1fa950946a3c43ebbdf5bffeb00ff843e/README.md).
- **Relevant capability (fact).** Temporal validity and entity relationships support changing knowledge and historical recall.
- **Likely strength (inference, medium confidence).** Suits products whose primary job is constructing and querying a context graph.
- **Likely weakness for this decision (inference, high confidence).** A graph framework adds graph construction and store integration work. The fleet already has Hindsight and the vault source Markdown.
- **Momentum (fact).** 33,182 stars, 3,424 forks, 586 open issues/PRs combined. [Repository API](https://api.github.com/repos/getzep/graphiti).

## 3. Quick comparison

| Customer job | Bespoke second brain | OB1 | Hindsight | Mem0 / Graphiti |
| --- | --- | --- | --- | --- |
| One brain across AI clients | Proposed shared MCP over existing fleet stores | Core promise and remote connector | Cross-bank API and MCP | Developer memory and graph integrations |
| Find a useful prior fact | Proposed explicit bank/type, compact source refs | Semantic thought search, default limit 10 | Fact-type recall and provenance | Memory or graph query |
| Save a supported fact | Proposed bounded retain, source, guard and operation status | Capture with embedding and metadata | Async retain and status | API-managed memory/graph writes |
| Inspect the source document | Proposed remote vault search plus exact paginated Markdown read | Obsidian import recipe; fetch stored thought | Exact document read, generated pages | Requires external document integration |
| Synthesize a supported answer | Proposed reflect with citations | Extensions/workflows; core search reads thoughts | Native reflect | Agent synthesis uses retrieved memory/graph |
| Browse or inspect memory inventory | Existing upstream administrative tools | Core list and stats | List and bank statistics | Backend-dependent inspection |
| Run without Hermes | Required; implementation proposed | Standalone deployment | Existing standalone service | Standalone backends possible |
| Hosting and auth | Proposed stdio and header-authenticated Streamable HTTP | Remote edge function with access key | Existing key-gated service | Platform/deployment-specific |
| Evidence quality | Design and live upstream inventory; adoption unmeasured | Pinned source, docs and user-reported issues | Live API plus release-matched source | Public repository source and metadata |

## 4. So what?

### Market segments and player map

- **Fact.** Personal shared memory is OB1's stated user job. A developer-facing agent memory engine is Hindsight and Mem0's job. Temporal graph builders such as Graphiti address a narrower data/model problem. A local LLM wiki addresses maintainable Markdown knowledge and provenance. The fleet status quo combines these layers through client-specific tools and Hermes. [OB1 README](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/README.md), [Hindsight](https://github.com/vectorize-io/hindsight), [Mem0](https://github.com/mem0ai/mem0), [Graphiti](https://github.com/getzep/graphiti).
- **Inference, high confidence.** For the fleet, the most relevant substitute is its existing Hindsight connector and local vault search. Keeping those workflows may be cheaper than adopting a new memory backend. The new product must reduce client-specific work to justify itself.
- **Fact.** OB1's guide proposes Supabase's free tier and OpenRouter credits; the guide's cost estimate is a claim by the vendor, without observed fleet spend. Hindsight's fleet policy records paid extraction and the suspension of automatic projection. The user has ruled out another store or autonomous processing. [OB1 setup](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/docs/01-getting-started.md#L7-L17), [fleet inventory](../specs/SPEC-second-brain-mcp.md#inventory-and-evidence-of-record).
- **Inference, medium confidence.** There is attention toward interoperable AI memory across these public repositories, but no comparable active-use, revenue or pricing evidence for the specific fleet segment. No TAM, growth or share estimate is supported.

### Demand signals and counterevidence

| Public report | Observed signal | Product implication |
| --- | --- | --- |
| [OB1 issue 36](https://github.com/NateBJones-Projects/OB1/issues/36), closed, 8 comments | Extensions expose more tools and increase client context weight. | Inference: one bounded tool surface matters more than feature catalog size. |
| [OB1 issue 256](https://github.com/NateBJones-Projects/OB1/issues/256), closed, 3 comments | One-key deployment faces per-agent identity questions in fleets. | Inference: document the existing shared-key trust boundary. Richard explicitly excluded new identity governance. |
| [OB1 issues 73](https://github.com/NateBJones-Projects/OB1/issues/73), [340](https://github.com/NateBJones-Projects/OB1/issues/340), [424](https://github.com/NateBJones-Projects/OB1/issues/424), and [487](https://github.com/NateBJones-Projects/OB1/issues/487), open | Reported timeouts, required OAuth registration and auth status mismatch. | Inference: test both transport paths through standard SDK clients and make supported authentication explicit. |
| [OB1 issue 272](https://github.com/NateBJones-Projects/OB1/issues/272), open, 2 comments | Reported standard read path returns pending or orphan sidecar rows. | Inference: exposure of read/write states and provenance needs observable contracts. |
| [OB1 issue 501](https://github.com/NateBJones-Projects/OB1/issues/501), open | Proposed deterministic redaction before ingest. | Inference: enforce existing fleet restrictions before upstream retain; avoid asserting a complete classifier. |
| [OB1 issue 529](https://github.com/NateBJones-Projects/OB1/issues/529), open, 3 comments | Proposed a labeled synthetic retrieval benchmark. | Inference: deterministic source and retrieval fixtures are an initial acceptance baseline. |

These are individual public reports, including reports for earlier versions or specific branches. They establish questions to test. Current failure rates and prevalence remain unknown.

### Three strategy implications

1. **Inference, high confidence.** Deliver the same shared personal-brain experience as OB1 while retaining Hindsight and remote vault identity. The product uses the incumbent stores for all persisted memory. [OB1 core](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts).
2. **Inference, high confidence.** Support stdio and authenticated stateless Streamable HTTP. The latter enables remote clients without a vault mount or shell. Use the existing key through a header, and state that clients requiring OAuth discovery are outside the tested auth profile. [Remote connection](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/primitives/remote-mcp/README.md), [issue 340](https://github.com/NateBJones-Projects/OB1/issues/340).
3. **Inference, high confidence.** Retain the six tools already grounded in the brief: recall, retain, reflect, retain status, vault search and vault read. The OB1 browse/stats tools and extension catalog are useful reference capabilities. The incumbent Hindsight API already provides those, and no fleet request establishes a need to duplicate them in the initial surface. [OB1 core](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts), [spec](../specs/SPEC-second-brain-mcp.md).

### Two competitive risks

- **Inference, high confidence.** A proxy adds a dependency and request latency. It fails the business case if clients with existing Hindsight access still do equivalent work or if the wrapper spends more context than it saves.
- **Inference, high confidence.** One shared key makes remote deployment a trusted-client product. It does not establish per-client identity, and clients already holding the upstream key can call Hindsight directly. OB1 has a public report on the same boundary. [Issue 256](https://github.com/NateBJones-Projects/OB1/issues/256).

### Two product opportunities

- **Inference, high confidence.** Make source Markdown retrieval first-class, with document ID and revision, while allowing synthesized facts to point back to documents. OB1's Obsidian recipe imports notes into thoughts; existing fleet data supplies the original remote Markdown. [OB1 Obsidian import](https://github.com/NateBJones-Projects/OB1/tree/238df6cefd307745d1fe49d10b96797903bf25ac/recipes/obsidian-vault-import).
- **Inference, medium confidence.** Keep the capture receipt and source reference compact and deterministic. OB1's separate provenance schema adds review states and audit tables; this fleet already has governing retention rules and asked for no new governance layer. [OB1 agent memory provenance](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/docs/safe-agent-memory-provenance.md).

### Three assumptions to validate

- **Assumption.** At least the named fleet clients can launch stdio MCP or authenticate a remote request with a configured header. Demonstrate standard SDK interoperability and document connector-specific limitations.
- **Assumption.** The remote mirror's semantic document search is useful enough for the initial product despite paused updates. Test representative vault search and exact read against the existing store.
- **Assumption.** The product reduces context use and Hermes handoffs in real tasks. Measure result bytes now and client-context tokens and avoided handoffs after adoption.

The positioning for this release is a shared, Hindsight-backed personal brain for authorized fleet and generic MCP clients, with direct access to personal memory and stored vault evidence. The distinguishing capabilities are explicit bank identity, compact source references, bounded writes, and independent use without Hermes. The [product specification](../specs/SPEC-second-brain-mcp.md) defines the implementation and release criteria.
