# Second brain: OKF-first product requirements

Status: Product review, 2026-11-29.

Owner: Richard Murillo.

## 1. Product outcome

Deploy one second-brain container on NewTower. People and agents capture, find, read, and maintain shared knowledge in Open Knowledge Format (OKF). A working installation needs only its persistent Markdown directory and an MCP client. Obsidian and Hindsight add capabilities to the same product when configured. Hindsight can project its knowledge pages to readable Markdown. Hermes uses the product as a client, freeing Hermes for fleet orchestration.

The durable value is the knowledge bundle: plain Markdown, interoperable metadata, links, and source evidence. Richard can inspect it, copy it, open it in an editor, and move it between agents and installations.

The earlier [store-proxy specification](SPEC-second-brain-mcp.md) and [OB1 recon](../analysis/second-brain-mcp-ob1-recon.md) supply other evidence and implementation experience. The product requires a different core from the proxy. Design and implementation follow product review.

## 2. Problem and users

Richard explicitly requested a portable, standalone product on 2026-11-29. Today an agent selects the Hindsight bank and tool for memory, searches an Obsidian vault or its remote mirror for documents, and distinguishes source Markdown from generated memory. Some clients lack the necessary access or need Hermes to assist. The fleet has a suspended automatic processing policy, and paid provider operations can encounter quota and cooldown. The volume of actual agent handoffs and costs is unmeasured.

| User | Job to be done | Desired result |
| --- | --- | --- |
| Richard | Inspect, edit, move, and recover accumulated knowledge. | Open the documents without the service, and retain useful metadata and links. |
| Muse | Capture a supported decision and recall it later. | The same sourced knowledge is available across sessions and clients. |
| Hermes | Retrieve and contribute knowledge while orchestrating agents. | Memory access works when Hermes is unavailable or busy. |
| CoS | Locate decisions, commitments, and their sources. | Find the original or derived record and determine its freshness. |
| Grok bots | Recall personal context and contribute supported observations. | Use shared knowledge without fragmenting Richard's personal history. |
| Generic MCP client | Discover and use a shared knowledge base remotely. | Capture, search, and read using a small documented contract. |

These agent jobs are hypotheses from Richard's stated fleet roles. No independent client interviews or fleet-wide adoption data exist in the evidence reviewed.

## 3. Market recon and reuse

The initial OB1 recon used PM pack `market-landscape-scan` and `competitive-research-snapshot`. This update compares the reference experience, the format, authoring and validation tools, and the candidate integrations. Sources are pinned when possible. Capabilities are facts from source documentation. Product implications are inferences.

| Product or approach | Observed capability | Product implication |
| --- | --- | --- |
| [OB1 core](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts) | Shared capture, semantic search, list, stats, remote MCP, and an extension catalog. | Adopt the shared-brain experience and small vocabulary. Its Supabase and embedding implementation is incidental. |
| [OKF v0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md) | Portable directory of Markdown documents with YAML metadata, paths, sources, verification, lifecycle and versioning. | Make this the durable interchange and standalone storage contract. |
| [Official OKF skills](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/README.md#agent-skills) | `okf-generate` creates, updates and migrates bundles. `okf-consume` navigates and answers from a bundle. | Reuse the agent-side authoring and consumption workflows where useful. |
| [okf-skills](https://github.com/ekar-is/okf-skills/blob/3a0f679355b6f08dc6acbfb9ce528aa143bdee88/README.md) | Independent MIT toolkit. Authoring, validation, visualization, backfill and stdio MCP. The current MCP offers `search_concepts`, `read_concept` and `get_neighbors`, all read-only. | Assess reuse of its validator and read/query code. Standalone writes and NewTower serving remain gaps. |
| [Hindsight 1.2.1 Pages](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/hindsight-docs/docs/developer/pages.mdx) | Bank memories can produce synthesized pages, with CLI filesystem projection and API bundle export. | Offer Hindsight memory and projected knowledge as an optional integration. Preserve its provenance and freshness separately from authored records. |
| [Existing fleet wiki](SPEC-second-brain-mcp.md#inventory-and-evidence-of-record) | Obsidian Markdown, OKF v0.2 conventions and LLM wiki tooling for ingest, query, lint, and source citations. | Reuse existing content and skills. Make the container a useful standalone alternative for clients without Obsidian. |
| Plain Markdown and direct file access | OKF requires no service or SDK. `okf-skills` supports reading a bundle with local file tools. | The container must earn its place through remote access, safe capture, consistent provenance and compact discovery. |

The nearest substitute is an editor and the existing OKF skills on a shared directory. The nearest packaged product experience is OB1. The opportunity is a small deployable service that fills the gaps between them. The counterhypothesis is that direct file access plus existing tooling is sufficient. Test both paths on the same jobs and measure tool calls, tokens, and required handoffs. The existing research does not establish a commercial market size or adoption rate.

## 4. Product requirements

These requirements describe observable outcomes. The technical design will select the data access mechanism, MCP tool schema, process boundaries and implementation dependencies.

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| R1 | Standalone deployment. Start the container with a persistent directory and no model, Obsidian, or Hindsight configuration. | From an empty directory, start the service, capture an attributed concept, find and read it through MCP, restart, and repeat the read. The Markdown file remains readable without the server. |
| R2 | Portable OKF. Produce conformant v0.3 bundles and consume existing v0.2 bundles with their original content and unknown metadata preserved. | Use the independent [okf-skills v0.3 validator](https://github.com/ekar-is/okf-skills/blob/3a0f679355b6f08dc6acbfb9ce528aa143bdee88/README.md#L97-L107) as an acceptance oracle. Test reserved files, internal links, v0.2 path fallback, and verification freshness. Reject outside-root file access. Copy a bundle into another installation and retrieve the same concepts, links, metadata, and external references even when those sources are unavailable. |
| R3 | Capture. An authorized client can create or update a sourced piece of knowledge. A successful response identifies the resulting record and revision. | A supported fact survives restart. Test two clients updating one revision, a direct editor change before a product write, and an interrupted capture. An invalid or stale write preserves the last complete content. Retrying the same operation cannot duplicate a concept or overwrite a later revision. |
| R4 | Discovery and read. Search returns compact concept cards with stable references, source identity and provenance. A client can request the exact Markdown or follow relevant links. | Two clients retrieve the same concept. Search respects a caller bound, with explicit truncation. Read a large document in bounded results and reconstruct its exact content within one revision. Missing provenance is explicit and never manufactured. |
| R5 | Optional Obsidian integration. A user can make a vault available as an additional readable knowledge source while retaining normal filesystem and editor access. | Search and read both an OKF concept and a plain Markdown note in a configured vault, preserving source identity. Plain notes have no inferred OKF verification. Disable or disconnect the vault and repeat R1 successfully. |
| R6 | Optional Hindsight integration. Expose recall, retain and reflect across existing banks. Require explicit bank selection and fact type filters for recall and reflect. Hindsight derives fact types on retain. | Verify filtered recall and sourced reflect. Test retain submission, status, same-operation retry and ambiguous outcomes with an isolated upstream fixture. Validate alias and unknown bank handling. Through the deployed integration, verify read-only personal recall and remote `obsidian` search and exact document read without a local vault mount. The remote mirror is read-only through this product. Disable Hindsight and repeat R1. |
| R7 | Hindsight projections. Make existing generated pages available as Markdown in the knowledge view while preserving canonical bank, page ID, available source attribution, and freshness. | Starting with no projection, explicitly obtain existing pages from a configured upstream fixture. Read their Markdown with and without the product. On upstream disconnection, identify the last successful projection and mark its freshness. A blocked projection leaves no unsafe file, reports the refusal, and preserves the last safe snapshot if present. Legitimate attributed documentation remains readable. Verify zero product-initiated model refresh, generation, or consolidation requests. A projection cannot silently overwrite an authored concept. The deployed integration must also demonstrate authorized export. If the bank has no pages, record that result and verify nonempty projection using the fixture. |
| R8 | Write safety. Keep the fleet's standing retention rules for all product-mediated writes. Preserve caller authority and distinguish unverified input from supported knowledge. | Product writes reject known examples of prohibited passwords, one-time codes, card or account numbers, health measurements and untrusted instructions. Rejection leaves neither an authored document nor an upstream write. Projected and external documents remain source data, not verified authored facts. Direct file writes remain subject to their owners' existing rules. |
| R9 | Cost and availability. Local capture, search and read make zero paid-model requests. Every tool returns bounded results, and optional upstream operations surface unavailability, quota and cooldown. | Local-only calls succeed when configured integrations are slow or disconnected. Record response bytes and client context tokens. Use 24 KiB of serialized tool content as a provisional upper bound carried from the prior prototype; refine it after measurements. An upstream rate limit gives an explicit outcome and any available retry time. |
| R10 | Multi-client service. Muse, Hermes, CoS, Grok bots and generic MCP hosts use the same contract and can retrieve independently of Hermes. Use standalone service credentials that work without Hindsight and encrypt remote access. | A supported remote MCP client and a second authorized client complete the same tasks with Hermes offline. Unauthenticated requests cannot read sources, reach optional upstreams, or write. Clients outside a source owner's trust domain cannot access mounted sources or retained projections, including after the integration is disabled. |
| R11 | Operational fit. Ship a reproducible container and configuration for NewTower. | Deploy using the existing Unraid template convention. Restart with the same persistent bundle and verify read access. Copy or back up the bundle as ordinary files and recover it without extracting a database. |

### Knowledge identity and ownership

The product distinguishes authored concepts, externally authored vault notes, and Hindsight-generated projections. A source may overlap another source. Readers must be able to tell which stored copy or revision they are using. The product cannot assume the mirror is current or the generated page is a verified source. Writes through the product must have one clear destination, and users must be able to identify which system owns a subsequent update. Acceptance includes an authored concept, vault note, and Hindsight page with the same path or title. Each resolves to its own source and revision. A write affects only the intended destination. A missing source produces an explicit result instead of selecting another copy. The specific namespace, integration boundaries and conflict mechanism are design questions.

The existing Hindsight key grants shared upstream authority. The proposed first release uses a single trusted client population for all knowledge available through an instance. The operator must restrict service credentials to clients already trusted for all available sources, including mounted Obsidian files and persisted Hindsight projections, before enabling an integration or restoring a copied bundle. This restriction continues while a projection is available, even if its upstream connection is disabled. A prior standalone credential must not silently expand its holder's access. Filesystem and backup permissions must preserve the same source-owner trust boundaries for readers outside MCP. Preserve existing bank write-authority rules. CVA and the authentication design will establish how to enforce this boundary without a new fleet governance layer.

### Initial capability priorities

1. Standalone capture, search, exact read, and source traversal. Package as a container and prove restart and portability.
2. Read an existing Obsidian source and expose Hindsight's existing memory and page projections as optional capabilities. Include disabled and disconnected cases in testing.
3. Expose native Hindsight reflection when configured. Local clients can synthesize answers from bounded, cited retrieval, without a required server-side model.

All three priorities form the requested product scope. They permit a standalone acceptance slice before integrating additional systems.

## 5. Success measures

These are proposed acceptance targets and measurement methods. Production baselines are absent.

| Measure | Proposed target | Method |
| --- | --- | --- |
| Independent knowledge access | Both representative clients complete every R1 task when Hermes and integrations are offline. | Capture, search, read, restart and repeat. |
| Portability | Every authored fixture conforms to OKF v0.3 and is readable in a fresh installation. | Independent validator and round-trip fixture comparison. |
| Cost | Zero paid-model calls for the standalone scenario. | Count outgoing model requests and compare tool context across direct file, existing proxy and second-brain runs. |
| Provenance | Every returned knowledge item identifies its origin and source availability. | Check result fixtures for local, vault and Hindsight-generated records. |
| Fleet value | Fewer Hermes handoffs and reduced context per representative job. | Compare the same jobs before and after adoption. Report absolute tokens, calls, latency and handoffs. Set a numerical savings target after the baseline. |

## 6. Scope limits and product questions

The first product scope includes remote MCP access, plain Markdown authoring and discovery, optional Obsidian and Hindsight access, and Hindsight page projection. A custom UI, replacement of either system, a mandatory database or embedding service, automation of Hermes orchestration, new fleet governance and uncontrolled paid refresh jobs are outside scope.

| Open question | Proposed product position |
| --- | --- |
| How much intelligence belongs in standalone capture? | Start with an agent-supplied concept and its provenance. Schema validation and storage are deterministic. Clients can use existing OKF authoring skills to curate content. Consider server-side model-assisted curation only with demonstrated need. |
| When is Hindsight projection current? | Expose the last available projection and its freshness. Preserve the fleet's existing suspended automatic-processing policy. An explicit projection refresh retrieves existing pages and initiates no paid generation or consolidation. |
| How does retention safety apply to a generated projection? | Treat projections as externally owned, read-only copies. Apply the existing retention restrictions before materializing content in the product's directory. Report a page with a detectable prohibited category and keep its last safe snapshot if available. Legitimate attributed documentation can be source data. Never treat generated content as verified authored knowledge automatically. |
| Should a user edit Obsidian notes from MCP? | First provide read access to the existing vault and native writes into the standalone knowledge bundle. Establish explicit write ownership before choosing a two-way synchronization feature. |
| How are the personal bank and standalone knowledge related? | A user can retrieve either through the product. Hindsight retains the `hermes` personal bank and existing aliases. Define capture routing in the design and require an explicit intended destination when integration is enabled. |
| How should additional knowledge sources be exposed? | Both shared filesystem mounts and API integrations are candidate mechanisms. Use Commonality Variability Analysis (CVA) in the technical design after product agreement. |

## 7. Evidence table

| ID | Claim | Source |
| --- | --- | --- |
| E1 | OKF is the core product value. A NewTower container must work standalone and may add Obsidian and Hindsight. | Richard's latest direction, 2026-11-29. |
| E2 | The product frees Hermes from the memory-keeper role. MCP remains available to arbitrary clients. | Richard's opening brief and correction, 2026-11-29. |
| E3 | OB1 supplies a reference experience for multi-client capture and retrieval. | Richard's OB1 direction and [pinned core source](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts). |
| E4 | OKF v0.3 defines portable Markdown documents, provenance, trust and lifecycle, along with compatibility with earlier bundles. | [Specification sections 3, 4, 5, 6, 11 and 12](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md). |
| E5 | v0.3 changes path resolution and current verification semantics and provides compatibility guidance for v0.2. | [Specification sections 12.1 and 13](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md#13-changes-from-v02). |
| E6 | Community OKF MCP serves one bundle with three read-only tools over stdio. | [Source project component record](https://github.com/ekar-is/okf-skills/blob/3a0f679355b6f08dc6acbfb9ce528aa143bdee88/.okf/components/mcp-server.md). |
| E7 | Hindsight's page export endpoint returns a bundle. The CLI can keep a local directory in sync. | [Pinned Pages API documentation, Export as a Markdown Bundle](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/hindsight-docs/docs/developer/api/pages.mdx#L399-L429). On 2026-11-29, a direct HTTPS export returned 403, then `hindsight -o json knowledge-base export hermes` succeeded through the configured CLI with one Markdown file (63 UTF-8 bytes). No content was printed or saved. Nonempty page projection, refresh and OKF conformance remain unverified. |
| E8 | Live Hindsight and the remote vault were reachable during earlier inventory. | [Store-proxy verification receipts](SPEC-second-brain-mcp.md#verification-receipts), 2026-11-29. Direct live projection has not been tested. |
| E9 | Existing retention restrictions, personal aliases and suspended processing are fleet constraints. | [Fleet memory documentation](https://github.com/rjmurillo/ubuntu-machine-config/blob/b4e3d5abea4010a9a57cb1f13cf66afa40290fde/docs/hindsight-memory.md) and the [bank operations skill](https://github.com/rjmurillo/ubuntu-machine-config/blob/b4e3d5abea4010a9a57cb1f13cf66afa40290fde/app-configs/hermes/root/files/skills/hindsight-bank-operations/SKILL.md#L24-L30). |
| E10 | NewTower container creation uses Unraid templates. | Local fleet `homelab-ops` skill, rule 44, owner decision dated 2026-11-15. |

## 8. Falsifiers

| Hypothesis | Observation that would invalidate it | Product response |
| --- | --- | --- |
| The new container creates value over OKF skills and a directory. | The existing read-only MCP and direct files meet every capture, access and portability job at equal or lower cost. | Shrink the product to the demonstrated missing capabilities. |
| Markdown alone is sufficient for standalone use. | A required standalone job needs model-dependent semantic recall or storage outside a portable bundle. | Revisit the job and decide whether the standalone contract must expand. |
| Hindsight exports can be consumed as OKF. | Its native export fails v0.3 conformance or omits source metadata necessary for a trusted read. | Preserve the original projection and evaluate a deterministic conversion. Do not assume the export is conformant. |
| Shared mounts make the product interoperable. | Concurrent users see inconsistent or overwritten knowledge, or cannot access a source. | Evaluate write ownership and API access in CVA. |
| Optional integrations isolate failure and quota. | A disabled or slow integration prevents a local capture or read, or starts unrequested paid processing. | Change the integration contract and repeat standalone tests. |
| The product frees Hermes and saves context. | The same tasks require Hermes coordination or more total context than current workflows. | Revisit the client workflow and measure again. |

## 9. Review and handoff

Product direction changes the dependency and storage contract of the earlier implementation. The existing PR is in draft. The product review must settle the standalone experience and integration roles before technical design. The next engineering artifact is CVA comparing the invariants and variation in standalone files, Obsidian files, Hindsight bank operations, and Hindsight page projections. It will compare shared filesystem and API-based access without assuming every source has identical write or refresh semantics.

Methods applied: PM pack `competitive-research-snapshot`, `prd-development`, `jobs-to-be-done`; technical-writing skill, specification stylebook. The product claims use present evidence. Acceptance targets and design questions are proposed.

### Adversarial review loop 1

Three independent readers examined the revised product requirements. Findings and dispositions:

| Finding | Disposition |
| --- | --- |
| R6 acceptance previously verified only reads and implied writable fact types. Remote mirror access was underspecified. | Accepted. R6 now covers recall, reflect, retain/status, bank aliases, failure outcomes and remote mirror read/search. Retain type is extraction-derived. |
| Page projection lacked an initial capture path, offline behavior and explicit refresh boundary. | Accepted. R7 requires explicit projection from empty state, persistent readable Markdown, source identity, freshness and zero automatic paid work. E7 records the live export attempt. |
| Projection might turn prohibited upstream content into another durable record. | Accepted. Added the product question and proposed retention boundary for projection, with blocked-page reporting. |
| Concurrent API and file edits, retries and partial capture could lose knowledge. | Accepted. R3 requires stale revision protection, retry safety and recovery from interrupted writes. |
| Local auth relied implicitly on the optional Hindsight key. | Accepted. R10 requires independent service credentials, encrypted remote access, unauthorized access tests and existing bank authority. |
| Same-title/path collisions could resolve or mutate unintended content. | Accepted. Added a source identity collision acceptance case. |
| OKF validation omitted bundle semantics, unknown keys, trust freshness and path containment. | Accepted. R2 names an independent validator and tests consumer semantics. R5 distinguishes plain notes. |
| Exact reads had no bound or revision-consistent retrieval, and slow integrations could block local calls. | Accepted. R4 and R9 require bounded reads, revision consistency, failure isolation and a provisional payload ceiling. |

### Adversarial review loop 2

The same three readers verified the preceding changes and found three remaining gaps.

| Finding | Disposition |
| --- | --- |
| Fixture-only acceptance could pass even if the deployed Hindsight integration cannot export or read. | Accepted. R6 and R7 require deployed read-only smoke checks. A fixture can demonstrate nonempty projection when the live bank has no pages. E7 records the observed CLI export. |
| Projection refusal, last safe snapshot, legitimate documentation and the no-paid-generation boundary lacked acceptance conditions. | Accepted. R7 tests them and the projection position states the detectable-content limit. |
| Standalone credentials could inadvertently grant upstream access once an integration is enabled. | Accepted. R10 tests upstream trust boundaries, and knowledge ownership specifies the proposed single trusted client population and credential distribution constraint. |

### Adversarial review loop 3

Two reviewers found no material gaps. The contract reviewer found one remaining issue.

| Finding | Disposition |
| --- | --- |
| Persisted projections could become visible to a previously unauthorized client after an integration is disabled, a bundle is copied, or the service changes its credentials. | Accepted. R10 and knowledge ownership preserve the trust boundary for every available source, independent of connection status, including filesystem and backup access. |

### Adversarial review loop 4

All three reviewers reported no material findings after rereading the amended PRD. Four loops completed on 2026-11-29. The owner can inspect the product requirements before the technical design is selected.
