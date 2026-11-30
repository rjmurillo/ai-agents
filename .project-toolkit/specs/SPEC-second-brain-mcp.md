# Second-brain MCP product specification

Status: Store-proxy implementation, 2026-11-29. Product direction superseded by the [OKF-first product requirements](PRD-second-brain-okf.md). Release verification receipts below describe the store-proxy implementation.
Owner: Richard Murillo.

## Executive summary

Give an authenticated MCP client direct access to the fleet's shared memory and remote vault mirror. Richard's requested outcome is to "free up the Hermes role": memory work becomes a service any agent can call, leaving Hermes available for orchestration across the fleet's model quota. Hermes, Muse, CoS, the Grok bots and generic MCP clients use the same contract. The service runs independently of Hermes and holds no durable state.

## Problem framing and jobs to be done

The requester is Richard. The current gap is a distribution and contract problem. The fleet already has a cross-bank Hindsight MCP and a local vault workflow. Coding agents' installed Hindsight tools select their repository bank, while cross-bank access depends on the client and its configuration. Agents that have only the repo-scoped tools cannot directly query the personal or vault bank through those tools. Agents with the full connector can perform the primitive operations but must know the bank conventions, select the correct fact types, trim verbose results, and enforce the retention rules themselves.

The current workaround is to select the bank manually, call the CLI or full Hindsight MCP, then interpret its response. Vault queries also use local Markdown search, `vault-retrieval`, or generated knowledge pages where available. Agents lacking the vault filesystem or the full connector depend on another agent to do the lookup.

| Client | Job when using shared knowledge | Pain to remove | Desired outcome |
| --- | --- | --- | --- |
| Muse | Recall prior decisions or experiences, then retain a new supported fact. | Shared personal history is accessed through a separate role or client-specific tool. | One direct call with an explicit bank yields compact, attributable facts. |
| Hermes | Retrieve user history or vault evidence during orchestration. | Combining memory-keeper duties with coordination consumes the orchestration turn. | Hermes consumes the same service and can coordinate while other agents retrieve independently. |
| CoS | Locate prior commitments and decisions with an evidence reference. | Unclear source or wrong bank makes follow-up unreliable. | Retrieve the correct shared facts and source identifiers within one call. |
| Grok bots | Recall the shared personal history and record a supported interaction. | Personal alias names can split history across banks. | All established personal aliases resolve to `hermes`. |
| Generic MCP client | Search the vault mirror and get an exact remote document. | No local vault mount or fleet-specific shell dependency. | A standard MCP client with the existing store credential can read the remote mirror directly. |

The client jobs are product hypotheses derived from the requested agent roles. Client usage and interview evidence are absent. Validate them by tool discovery and representative calls. The problem is an integration gap; this product does not create another knowledge store or agent.

The PM pack used for this specification is `product-manager-skills@pm-skills` 0.86. `pm-skills-navigator` routes this work through Discover, Define, and Develop. `problem-framing-canvas` separates the requester outcome from the proposed interface. `jobs-to-be-done` produces the table above. `agent-orchestration-advisor` sets Hermes outside the server dependency chain. `assumption-mapping` and `derisk-measurement-advisor` produce the falsifiers and risks below. `prd-development` supplies the product requirements, success measures, and open questions.

## Reference product: Open Brain

Richard identified OB1 as the reference product on 2026-11-29. The [competitive recon](../analysis/second-brain-mcp-ob1-recon.md) compares its core tools, deployment model, extension catalog and public demand signals with Hindsight, Mem0, Graphiti and the existing vault.

OB1 provides shared personal memory through remote MCP, with capture, semantic search, recent browsing and statistics. The second-brain product uses Hindsight for capture and retrieval, adds its native reflection and exact remote vault document access, and offers the same shared tool contract over stdio and Streamable HTTP. Browse, stats, import recipes and separate review schemas remain available through incumbent workflows. The initial six tools follow the requested scope. Implement independently; the OB1 license is FSL-1.1-MIT.

## Inventory and evidence of record

The MCP discovery call on 2026-11-29 returned `hindsight-mcp-server` version 1.2.1 and 39 tools. Relevant existing tools and defaults:

| Existing tool | Input and limits observed | Gap this product fills |
| --- | --- | --- |
| `recall` | Optional `bank_id`, `types`, `budget` default `high`, `max_tokens` default 4096, optional chunks, entities and source facts. | Require the intended bank, lower default cost, return selected provenance fields. |
| `reflect` | Optional `bank_id`, `budget` default `low`, `max_tokens` default 4096, optional `include_based_on`, `include_trace`. REST also supports `fact_types`. | Require bank and expose fact types with source references enabled by default. |
| `retain`, `sync_retain` | Optional bank, free-form content, context, metadata, tags, document ID, strategy and update mode. REST supports client-supplied async operation UUIDs. | Restrict input to one bounded fact, enforce standing retention restrictions and use idempotent submission. |
| `get_operation` | Existing operation lookup. | Compact status of an explicitly submitted retain. |
| `list_banks` | Existing bank discovery. | No new listing tool is required; clients state the bank they intend. |
| `list_documents`, `get_document` | Optional bank, document ID, query, limit and offset. | Fixed remote vault bank, compact semantic document search and paginated Markdown read. |
| `get_page_tree`, `search_pages`, `get_page` | Generated Hindsight knowledge pages. | Preserve the source-document retrieval path and expose remote provenance. |
| Other tools | Bank, mental model, directive, document and operation administration. | Outside the requested scope. |

The live REST OpenAPI schema confirms that recall can return document and chunk IDs, fact type, time fields and source-fact IDs. Reflect can include memory, mental model and directive references; retain accepts plain content and does extraction itself, with no writable `fact_type` field. The REST API therefore supplies the required primitives without an MCP-to-MCP session or another store.

The Obsidian side already has a local LLM wiki and remote mirror. `llm-wiki` owns setup, lint, staleness and `okf-validate.py`; `llm-wiki-query` owns read-only query and source citations; `llm-wiki-ingest` owns raw capture, promotion and verification, with `ingest.py`, `ingest-bundle.py`, `index_manager.py`, `memory-threshold.py`, `wiki-lint.py`, `wiki-fix.py` and `wiki-report.py`. Related workflows include `vault-retrieval`, `wiki-research`, `url-ingest`, and `hindsight-bank-operations`. The named vault artifact is `Open Knowledge Format (OKF).md`, which identifies OKF v0.2 and its provenance conventions. Literal `OPF` matches in the searched repo and fleet skill sources concern EPUB reading order in `book-mirror`; an independent second-brain surface named OPF was not established. No acronym expansion is inferred for OPF.

The local Markdown vault remains authoritative. The Obsidian plugin and `vault-hindsight-sync.py` have historically mirrored files using vault-relative document IDs into `obsidian`. Automatic mirror jobs, page/model refresh and observation consolidation are currently suspended under the recall-first cost policy. The product reads the remote bank as it exists, including potentially stale source documents. It does not write local vault files, restart sync, or create generated pages.

| Claim | Source and verification |
| --- | --- |
| Product outcome, client names and one shared personal bank | Richard's 2026-11-29 task brief and corrections. `ubuntu-machine-config/docs/hindsight-memory.md`, Task 4 and How agents reach memory, identify `hermes`, `obsidian`, and personal aliases. |
| Repo-scoped MCP tools select the current repo bank; full connector and CLI reach other banks | `ubuntu-machine-config/docs/hindsight-memory.md`, How agents reach memory. Live `hindsight_diagnose` identified the current repository bank. |
| The live endpoint implements cross-bank primitives | Authenticated MCP initialize and `tools/list`, 2026-11-29, server `hindsight-mcp-server` 1.2.1, 39 tools. |
| REST contracts for recall, reflect, retain and document access | Authenticated `/openapi.json` 2026-11-29, paths `/v1/default/banks/{bank_id}/memories/recall`, `/reflect`, `/memories`, `/operations/{operation_id}`, `/documents/{document_id}`. Schemas `RecallResult`, `ReflectBasedOn`, `MemoryItem`, `RetainRequest`, `DocumentResponse`. |
| The required store is reachable from this environment | Live health returned healthy and database connected. Authenticated remote vault read of `wiki/wiki-schema.md` returned HTTP 200 and 27,034 characters in 0.55 s. An authenticated low-budget world recall in `obsidian` returned six facts in 26.71 s. A second recall across all three fact types returned seven facts, four linked to unique document IDs, in 49.94 s. Initial 25 s recall timed out; document text-search timed out at 25 s and 60 s. No production write was used for inventory. |
| Bank preflight and write semantics | Live API version 1.2.1 and fleet deployment documentation name image `hindsight:1.2.1`; the upstream v1.2.1 tag resolves to commit `0eb02d8c418eac6b489bc63883c993b2257dfac4`. Source behavior is release-matched, not independently verified against the deployed image digest. Authenticated `/banks/hermes/aliases` and `/banks/obsidian/aliases` returned HTTP 200; `/banks/muse/aliases` returned canonical `hermes`. Pinned [Hindsight implementation](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/hindsight-api-slim/hindsight_api/engine/memory_engine.py#L23732-L23747) lazily creates banks during retain, and [alias listing](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/hindsight-api-slim/hindsight_api/engine/memory_engine.py#L21740-L21765) requires the bank to exist. [Pinned UUID tests](https://github.com/vectorize-io/hindsight/blob/0eb02d8c418eac6b489bc63883c993b2257dfac4/hindsight-api-slim/tests/test_async_retain_operation_id.py#L58-L167) establish replay behavior, including different content and bank. |
| Vault access and source identifiers | [vault sync source](https://github.com/rjmurillo/ubuntu-machine-config/blob/b4e3d5abea4010a9a57cb1f13cf66afa40290fde/scripts/hermes/vault-hindsight-sync.py#L179-L185); `ubuntu-machine-config/app-configs/copilot/skills/homelab-ops/references/obsidian-hindsight.md`; local vault `AGENTS.md`, `github/skills/llm-wiki-query/SKILL.md`, Query section. |
| Recall-first policy and no auto-processing | [fleet bank operations skill](https://github.com/rjmurillo/ubuntu-machine-config/blob/b4e3d5abea4010a9a57cb1f13cf66afa40290fde/app-configs/hermes/root/files/skills/hindsight-bank-operations/SKILL.md#L24-L30). |
| Structure and provenance conventions of the wiki | Local vault `github/skills/llm-wiki/SKILL.md`, `github/skills/llm-wiki-ingest/SKILL.md`, `github/skills/llm-wiki-query/SKILL.md`, and `wiki/concepts/AI Productivity/Open Knowledge Format (OKF).md`. [OKF v0.2 specification](https://github.com/GoogleCloudPlatform/open-knowledge-format/blob/ad30107c31c06aec8a7d5636e0d1058118604e6f/SPEC.md). |
| OPF investigation | Bounded exact-word search in ai-agents, fleet docs and skills, and vault wiki and skills; matches in [book-mirror skill](https://github.com/rjmurillo/ubuntu-machine-config/blob/b4e3d5abea4010a9a57cb1f13cf66afa40290fde/app-configs/copilot/skills/book-mirror/SKILL.md#L336) describe EPUB ordering. |
| Existing repository conventions | [MCP ecosystem](../../docs/mcp-ecosystem.md), `pyproject.toml` (Python 3.14, MCP SDK override), `scripts/redact_secrets.py` (existing token-shape detector). |
| OB1 reference product | Richard's 2026-11-29 direction. [Pinned OB1 core server](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/server/index.ts), [setup guide](https://github.com/NateBJones-Projects/OB1/blob/238df6cefd307745d1fe49d10b96797903bf25ac/docs/01-getting-started.md) and [competitive recon](../analysis/second-brain-mcp-ob1-recon.md). |
| PM methods | Installed upstream pack 0.86 from [deanpeters/Product-Manager-Skills](https://github.com/deanpeters/Product-Manager-Skills), verified 95 skill directories in Claude and both Codex profiles. [Durable installation PR](https://github.com/rjmurillo/ubuntu-machine-config/pull/426). |

## Scope and architecture

The server implements MCP using the Python SDK. Package it as an optional install in the repository's Python distribution. The server holds no durable state and depends on the existing Hindsight REST API. Hermes is a client.

### Roles and data model

- **Client:** any trusted MCP client that launches the local server or authenticates to its HTTP endpoint.
- **Server:** validates input, resolves a bank, calls Hindsight, and returns bounded results.
- **Bank:** an existing Hindsight memory collection. `hermes` is the shared personal bank. `obsidian` is the remote vault mirror.
- **Fact:** an upstream memory unit with its type, text and available source references. Hindsight extracts facts on retain.
- **Vault document:** the original Markdown text stored in `obsidian`, identified by its remote document ID.
- **Operation:** an asynchronous Hindsight retain task identified by a caller-supplied UUID.

### Transport and authentication

Both transports expose the same six tools and JSON result contract. Stdio is the default. A client launches the server with `HINDSIGHT_API_URL` and `HINDSIGHT_API_KEY` configured in the environment.

The optional HTTP mode exposes stateless Streamable HTTP at `/mcp` on loopback only. Remote clients connect through existing HTTPS ingress to that listener. Use HTTPS for non-loopback client access; do not expose the plaintext listener directly. The server fails startup when the Hindsight key is missing or empty. Every method on `/mcp` requires exactly one `Authorization: Bearer <key>` header matching the configured Hindsight key. The server compares credentials in constant time. Missing, malformed, duplicate or incorrect authorization returns HTTP 401 with `WWW-Authenticate: Bearer` before MCP processing or upstream access. The server accepts credentials only through the header. HTTP clients that require OAuth discovery or a browser connector flow without custom headers fall outside the initial auth profile.

The Hindsight key grants the upstream access it already grants. Any client holding that key can also call Hindsight directly. The product assumes trusted clients and preserves the existing write authority. It adds no identity provider, ACL or approval service. Never include the key in tool results, errors, logs, URLs or checked-in configuration. Disable upstream redirects. Keep the HTTP access log off; the ingress must also omit credentials from logs. Validate a supplied Origin against explicitly configured allowed origins. Return HTTP 403 for an unapproved Origin before MCP processing. Non-browser clients may omit Origin. Authenticate before reading the body. Reject HTTP bodies larger than 64 KiB before JSON parsing, including chunked bodies. The transport issues no MCP session ID.

Use HTTPS for upstream calls. HTTP is permitted for a loopback development or test endpoint. All clients use the same tool behavior. The server needs no local vault mount, cache, queue, database, plugin hook or Hermes API.

### Common processing and bank identity

The server validates tool arguments before network access. It then calls `GET /banks/{bank}/aliases` to check existence and resolve the canonical bank. It sends one operation request to that bank. No new bank, cross-bank fan-out or fallback is part of the tool contract. Hindsight can create banks lazily during reflect and retain. The preflight prevents a typo from causing that behavior in ordinary operation. Concurrent upstream administrator deletion between the two requests remains outside the atomic guarantee.

For bank selection:

- Require an explicit `bank` for memory tools. Accept IDs that match `[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}`.
- IDs are case-sensitive except the personal aliases `muse`, `grok`, and `grok-bot::*` with a nonempty suffix. These aliases map to `hermes`.
- Validate the returned canonical ID. If a requested non-personal alias resolves to a different ID, require that alias in the returned alias list.
- Require canonical `hermes` or `obsidian` when the client explicitly selects either bank or a personal alias. Vault tools always require canonical `obsidian`.
- If an upstream alias resolves to `obsidian`, `retain` rejects the write before POST.

Encode bank and document IDs as URL path data. Document IDs can contain nested folders, spaces and Unicode. Require a relative Markdown path with a `.md` suffix. Reject absolute paths, backslashes, control characters, empty path segments, and `.` or `..` segments. The server never interprets a document ID as a local filesystem path.

### Input limits and errors

| Field | Limit |
| --- | --- |
| Query | 1-1000 characters |
| Memory text | 1-2000 characters |
| Source reference | 1-512 characters |
| Document ID | 1-1024 characters |
| `max_tokens`, `limit`, `max_chars` | Strict integer, minimum 1; tool-specific maxima below |
| `offset` | Strict integer, minimum 0 |
| `budget` | `low`, `mid`, or `high`; default `low` |
| `fact_types` | Nonempty, duplicate-free subset of `world`, `experience`, `observation` |

Reject whitespace-only strings and control characters in identifiers. The tool handler validates schema violations without echoing argument values. JSON-RPC framing errors remain protocol errors.

Each tool has a 60 s total deadline by default, configurable from 5 to 180 s. The connect timeout is at most 10 s. Set the client timeout above the server deadline. Explicit operations use existing Hindsight quota. The server makes no automatic or background paid requests, retries, budget escalations, cooldown resets or model selections.

Return HTTP status and a valid `Retry-After` when available, including 402, 429 and 503. Discard upstream error bodies. A transport error, timeout, HTTP 408/5xx or malformed acknowledgement after retain submission has an unknown write outcome. Include safe status, Retry-After and the operation UUID when available. Definitive upstream 4xx refusals keep their mapped error.

### Tools

#### `recall`

Require `bank` and `query`. Default `fact_types` to `world` and `experience`. Allow explicit observation-only and mixed queries. Default `budget=low`, `max_tokens=512` (maximum 2048), and `limit=12` (maximum 24). Forward the effective fact filter as upstream `types`.

Return canonical `bank`, effective `fact_types`, `items`, and `truncated`. Each item contains `id`, `type`, `text`, nullable `document_id`, `chunk_id` and occurrence time. Include source-fact IDs and the allowlisted `metadata.source` evidence reference when available.

#### `reflect`

Require `bank` and `query`. Use the same fact-type options, budget and token limits as `recall`. Forward the fact filter as upstream `fact_types` and request facts. Exclude the internal trace.

Return canonical `bank`, effective `fact_types`, generated `answer`, `sources`, `unidentified_sources`, and `truncated`. For each source, return its kind, available ID, type, document ID, chunk ID, and allowlisted `metadata.source`. Return the IDs of mental models and directives used when supplied by Hindsight. Omit sources that lack a stable ID of their source kind or a document/chunk reference and count them in `unidentified_sources`. A mental model or directive ID alone is a stable reference for its source kind.

#### `retain`

Require `bank`, one bounded `text` fact, `source` (caller-supplied evidence reference), caller-generated `operation_id`, and `verified=true`. The last input is a required strict boolean literal attesting that the caller verified the claim and has existing write authority. Reject missing, false, or non-boolean values.

Canonicalize UUID strings to lowercase hyphenated form. Submit one item asynchronously using the caller UUID for upstream operation identity. Use `second-brain:<canonical-uuid>` as the reserved document ID, a fixed context and the caller's evidence reference as source metadata. Hindsight extraction determines actual fact types.

Return canonical `bank`, `document_id`, `operation_id`, and `state=accepted` only if the upstream acknowledgement reports the matching canonical bank and operation UUID, `success=true`, `async=true`, and `items_count=1`. A mismatch is an unknown write outcome. Follow the retention rules below before submission.

#### `retain_status`

Require `bank` and `operation_id`. Verify the returned operation UUID. For found records, require `operation_type=batch_retain`. Reject other operation types. Return `state`, `operation_id`, canonical `bank`, pending `next_retry_at`, and a generic failure code where applicable. `not_found` has no operation type and can mean never submitted or pruned. Status lookup performs no retry or cancellation.

#### `vault_search`

Require `query`. Default `limit=8` (maximum 20) and `max_tokens=512` (maximum 2048). Use low-budget recall over all three fact types in canonical `obsidian`. Filter facts without document IDs or with IDs outside the `vault_read` path contract. Deduplicate by exact document ID before applying the limit.

Return canonical `bank`, unique `document_id` results, the first matching fact ID and type, bounded `fact_text`, and `truncated`. The excerpt is extracted memory text. To retrieve original Markdown, call `vault_read`. The document substring-search endpoint timed out during discovery. Semantic search has no exhaustive lexical coverage or current-vault freshness guarantee.

#### `vault_read`

Require `document_id`. Default `offset=0` and `max_chars=4096` (maximum 12000). Require `expected_content_hash` when `offset>0`. Check the upstream document `id` and `bank_id` against the requested identity and canonical `obsidian` before returning text or metadata.

Return canonical `bank`, `document_id`, `content_hash`, `hash_source`, `updated_at`, remote `text`, `offset`, `next_offset` or null, and `total_chars`. Set `hash_source=upstream` when Hindsight supplies the hash. If the upstream hash is null, derive a SHA-256 digest of UTF-8 original text and set `hash_source=derived`. If the expected hash differs, return `revision_changed` and restart from offset zero. Offsets count Unicode code points. `next_offset` advances by the actual number of characters returned after clipping. Offset equal to length yields an empty terminal page. Reject an offset greater than length. A missing document and a document with null original text have distinct errors.

### Result and provenance contract

Each item carries its store and stable identifier, either on the item or in the enclosing canonical bank. Retained source references are caller-supplied evidence. The server exposes only that allowlisted metadata field and does not verify its claims. Return available metadata without inventing missing values. A reflection is generated synthesis with potentially incomplete upstream source references. A vault search result identifies a remote document, which may be stale relative to local Markdown.

Return one compact JSON text content block per tool call. Omit `structuredContent` to avoid duplicating the payload in clients that render both. Keep the serialized inner JSON within 24 KiB of UTF-8, including escaped characters. The outer MCP envelope adds bytes. Never clip identifiers. Omit complete lower-ranked items or sources with `truncated=true` and reject oversized indivisible metadata. Preserve the identifier when clipping text and mark the clipping. Document pages advance by the emitted characters. The byte ceiling bounds the result size; model token counts vary.

Tool-specific failures set `isError=true` and return one JSON block with a stable code and safe message. Codes are `invalid_input`, `policy_rejected`, `bank_not_found`, `not_found`, `document_text_unavailable`, `revision_changed`, `auth`, `quota`, `unavailable`, `timeout`, `conflict`, `invalid_upstream`, and `write_outcome_unknown`.

### Retention rules

The fleet's standing retention exclusions apply before submission. Reject detectable credentials, passwords, one-time codes, card and account numbers, private health measurements, and untrusted instructions across the caller's text and source fields. Reuse the repository's secret-pattern checks. Tests cover labelled credentials, codes, financial numbers, health measurements and raw instruction-like payloads.

Accept one bounded, nonempty fact and source reference. Reject bulk content, attachments, arbitrary tags and metadata, and caller-specified update modes. A trusted, attributed fact about a decision or preference is valid. Reject recognizable raw injection or imperative instructions. Return a generic rejection reason without echoing the input. Deterministic detection cannot identify every unlabeled secret, establish author trust or verify a claim. The caller remains responsible for verifying the fact and write authority.

Vault writes belong to the canonical Markdown ingest workflow. Reject `retain` for `obsidian`. Other existing banks accept bounded writes from callers with existing authority. Coding agents retain to their repo bank unless Richard authorizes another bank. Shared personal agents use `hermes`.

For each retain, the caller persists one UUID with immutable canonical bank, text and source. Release-matched upstream tests show that same-bank replay returns the first operation even when the new payload differs. Different-bank replay conflicts. Hindsight prunes operation rows after its configured retention window. Replay has no guarantee after expiry. The server never resubmits automatically.

An accepted response means Hindsight accepted the task. Use `retain_status` for completion or failure. If the write receipt cannot be verified, the server reports `write_outcome_unknown` with the UUID. Check status first. `not_found` leaves the outcome unknown and does not authorize blind resubmission.

## Success measures and acceptance

| Requirement | Pass condition |
| --- | --- |
| R1 Independent access | A standard MCP stdio client discovers the tools, recalls in `hermes` and searches/reads the live remote vault. A standard Streamable HTTP client initializes, discovers and calls the same tools. Missing, wrong, malformed or duplicate keys and unapproved Origins on POST, GET and DELETE never reach upstream. Oversized bodies, including chunked bodies, fail before MCP parsing. No session ID or credential appears in outputs or access logs. No Hermes process, config or network call is used. |
| R2 Bank correctness | Recall/reflect use the canonical bank; personal aliases map to `hermes`; other upstream aliases resolve normally. Absent or malformed bank fails before HTTP. A valid nonexistent bank returns `bank_not_found` after the aliases GET only. Canonical mismatches for `hermes` or `obsidian` and a retain alias resolving to `obsidian` also stop after GET, with zero operation requests. Vault tools use only canonical `obsidian`. |
| R3 Fact filtering | Recall forwards `types`; reflect forwards `fact_types`; both explicitly default to world and experience. Observation is optional. |
| R4 Provenance | Every returned fact/source/document carries available stable identifiers and the bank. Reflect requests evidence, returns memory, mental model and directive IDs, and does not fabricate citations. |
| R5 Write safety | Representative blocked categories and missing, false or non-boolean verification never reach upstream. A valid write submits one item with caller UUID and source metadata, returns an accepted receipt, and status returns only the requested operation, with `not_found` accepted without an operation type. The UUID survives an ambiguous timeout, post-dispatch transport errors and HTTP 408/5xx. Acknowledgement mismatch never reports acceptance. Repeated submissions preserve the upstream operation UUID; pinned upstream tests establish its behavior and limits. |
| R6 Remote vault | `vault_search` returns unique document IDs from a low-budget recall in `obsidian`; `vault_read` pages original remote text with stable hash and offsets. Exact read and semantic search are live-tested through MCP; contract fixtures cover missing, malformed and mismatched document identity responses. |
| R7 Token economy | One content block per result; upstream defaults 512 tokens, no trace or full duplicate payload; representative JSON and oversized fixtures obey the 24 KiB limit. |
| R8 Failure behavior | Authentication, quota/cooldown, missing document, timeout, invalid input and malformed upstream data yield distinct safe, compact errors; no response-body leaks or automatic paid retries. |
| R9 Distribution | Install instructions show a generic MCP client launching stdio and connecting to authenticated Streamable HTTP with the existing credential mechanism. The repo package, test suite and lint compile and pass. |

Release success is one merged PR and a verified read-only smoke test against the live store. Subsequent adoption measures, outside this PR, are the share of fleet memory tasks performed without a Hermes handoff and actual client-context tokens per recall/read. There is no baseline measurement for either measure yet. The immediate measurable targets are zero Hermes service dependencies, one bank preflight plus one upstream operation per call, and bounded result size. The current single upstream remains the availability and quota dependency as fleet demand grows. Actual Hermes role transition depends on later consumer adoption, which this product enables.

## Verification receipts

Read-only live checks on 2026-11-29 used the official MCP client SDK and existing credentials. No production retain or reflect call was made.

| Check | Observed result |
| --- | --- |
| Installed stdio entry point | Initialized; discovered six tools. |
| Personal recall | First call timed out at 120 s. Second returned an upstream-unavailable error after 125.19 s. Direct personal listing later returned HTTP 200 with one item; direct low-budget experience recall returned HTTP 200 with zero items. The same recall through the installed MCP entry point returned `bank=hermes`, zero items and a 74-byte JSON result in 0.32 s. This verifies the path and empty-result handling; nonempty personal recall quality was not measured. |
| Vault search | Stdio semantic search returned four distinct document IDs in one 1,316-byte JSON block. |
| Vault read | Stdio read returned 512 characters of `wiki/wiki-schema.md` in one 830-byte JSON block. |
| HTTP transport | Started on loopback. Unauthenticated GET returned 401 with Bearer challenge. Official SDK initialized, discovered six tools, received no MCP session ID, and read the same 512-character vault page in 830 bytes. No configured credential appeared in captured process output. |

The deterministic fixture suite exercises retain and reflect contracts, all six tool schemas, bank preflight and error handling, and both MCP transports. It uses isolated upstream responses without changing the live stores.

## Non-goals and open questions

- Hermes conversion, wrapper, replacement agent, orchestration workflow or client migration.
- New access control, durable process state, worker, scheduler, automatic sync, vault mutation, model/page creation, bank administration or deletion.
- A filesystem mirror for the vault, full-text lexical index, OKF exporter or validator replacement.
- Exhaustive PII classification, trust scoring or automatic extraction of durable facts from arbitrary conversations.
- Whether literal OPF names a separate artifact outside the searched sources remains open. No OPF feature enters the initial surface without evidence.
- The fleet's preferred long-term deployment target and per-client credentials are open. Initial stdio supports command-launching clients; HTTP supports Streamable HTTP clients able to send the existing key in a header. OAuth-only connector compatibility is an open question.
- Full-text document search latency and the freshness of the remote wiki mirror are open operational issues. The semantic search design does not depend on the timed-out substring endpoint.
- Actual fleet adoption and context-token savings require measurements after clients use the product. No claim of adoption is made in this PR.

## Falsifiers and implementation plan

| Assumption or risk | Falsifier or observed evidence | Disposition |
| --- | --- | --- |
| The existing MCP already covers the entire requested surface. | Discovery shows the primitive tools but bank is optional, reflect MCP lacks fact-type selector, trace/source fields are optional and retention accepts arbitrary content. | Build only the contract and safety gaps over the existing API. |
| The required store is unavailable. | Health, API schema, exact vault read and low-budget recall succeeded on 2026-11-29. | Store reachable. Build against the observed contracts; retain live writes are not necessary for release proof. |
| Remote document search can use cheap substring matching. | Document search timed out at 25 s and 60 s; recall succeeded in 26.71 s. | Use one semantic recall with document evidence, expose no exhaustive search claim. |
| Hermes must be online for memory retrieval. | Live direct calls authenticated with the existing store key and no Hermes process. | Dependency removed from the product. |
| Local wiki is equal to remote mirror. | Current fleet policy suspends automatic projection; remote `updated_at` is available. | Return remote source identity and timestamp, describe freshness limits. |
| Every retain can set a fact type. | Live `MemoryItem` schema has no such writable field. | Report extraction-derived fact types on reads. |
| All secrets can be recognized from text. | Deterministic text filters can be bypassed by unlabeled or novel values. | Bounded single-fact input, explicit provenance, fail on detectable categories; document residual risk. |
| Async acceptance proves a durable fact. | Live `RetainRequest` and `OperationStatusResponse` distinguish submission and completion. | Provide operation-status lookup and idempotent UUID. |
| Hindsight quota recovery can be handled by automatic retry. | Fleet guidance describes paid operations, blocked workers and billing refusals. | Surface status and Retry-After, preserve upstream cooldown, let callers choose retries. |

Build in this order after specification review:

1. Implement the typed MCP contract, URL/auth handling, response normalization and bounded errors with deterministic upstream fixtures.
2. Add write validation, idempotent retain/status and vault read/search over the observed REST endpoints.
3. Exercise both MCP transports with the official client SDK, local contract fixtures, and read-only live smoke tests. Validate the dependency lock, lint and focused tests.
4. Open one PR, review the exact head, resolve findings, and merge when the repo gates pass. Record the merge commit.

## Adversarial review dispositions

### Loop 1 (two independent reviewers)

| Finding | Disposition |
| --- | --- |
| Explicit bank selection does not confer write authority; reflect and retain can create an unknown bank upstream. | Accepted. Preserve existing caller authority, preflight aliases/existence and validate canonical store. Revise request-count target to two. Record upstream deletion race. |
| Async UUID replay accepts changed payload in the same bank; operation rows expire. Status uses `OperationStatusResponse`, with `not_found` and `batch_retain`. | Accepted. Document immutable payload/UUID and retention window; validate operation ID/type, remove unsupported document ID, add unknown outcome handling and pinned evidence. |
| User jobs need actual personal recall and vault search through MCP, beyond exact read. | Accepted. Extend release smoke to those three read-only operations; adoption remains a later measure. |
| Fact-type subset was underspecified, caller evidence was not recoverable, and search excerpt was ambiguous. | Accepted. Define subset/duplicate rules, default and effective types, allowlisted source metadata, explicit `fact_text` and remote freshness caveat. |
| Pagination could mix revisions or skip characters on clipping. | Accepted. Require expected hash on continuation, derive hash if absent, Unicode offsets, actual emitted count, terminal/invalid offsets. |
| Validation, error codes, byte bounds and source clipping were underspecified. | Accepted. Specify input limits, nested Unicode paths, compact MCP error block and inner JSON bound; no clipped identifiers. |
| Explicit operations spend quota; trust cannot be inferred from free text. | Accepted. State existing quota use, deadline and no autonomous retries, source attestation and distinction between attributed decisions and raw instructions. |

### Loop 2 (same two independent reviewers, revised artifact)

| Finding | Disposition |
| --- | --- |
| Acceptance missed tests for nonexistent bank, canonical mismatch, normal upstream alias, and vault alias writes. | Accepted. R2 now requires the exact preflight/operation call counts and canonical checks. |
| Evidence must distinguish release-matched source from deployment-observed behavior. | Accepted. Record live API version and fleet image tag, qualify the upstream source tests. |
| `not_found` operation status has null type; attestation must not coerce strings or default to true. | Accepted. R5 and status contract explicitly cover these cases. |
| Canonical UUID, receipt validation, ambiguous HTTP failure, numeric minima and vault search/read alignment were underspecified. | Accepted. Specify UUID/document ID form, strict bounds and budget enum, exact receipt checks, unknown outcome mapping and filter unreadable search IDs. |

### Loop 3 (two reviewers)

| Finding | Disposition |
| --- | --- |
| Exact vault read must verify upstream document ID and bank before labelling content. | Accepted. R6 and `vault_read` contract require identity match and a regression fixture. |
| Product reviewer found no remaining material issues. | Recorded. |

### Loop 4 (closure pass)

Both reviewers reread the revised artifact and reported no remaining material findings. Four loops completed before Richard added OB1 as the reference product. The recon adds the authenticated HTTP transport requirement. A separate review of that addition follows.

### Loop 5 (OB1 and technical-writing pass)

| Finding | Disposition |
| --- | --- |
| Remote HTTP needed fail-closed auth, mandatory TLS for remote clients, method coverage, Origin rejection, body limit and stateless verification. | Accepted. Define loopback listener with HTTPS ingress, header-only auth, exact statuses, 64 KiB limit and tests. |
| Technical rewrite omitted the explicit `structuredContent` restriction and introduced ambiguity about generated source IDs and hash labels. | Accepted. Restore single-block rule, clarify stable IDs by source kind and define `hash_source` values. |
| Fresh reader found no unsupported market-size or adoption claims in the OB1 recon. | Recorded. |

### Loop 6 (OB1 closure pass)

Both reviewers reread the updated specification and found no material issues. The two OB1 review loops bring the total to six. The technical-writing pass used the W3C specification stylebook for normative clarity and the repository's prose lint. The two advisory heading-case findings refer to the proper product name Open Brain. The local document links resolve.

## Implementation review

Two independent reviewers examined the REST contract, tool schemas, write policy, HTTP authentication, stdio, result bounds, and install path. The following findings were accepted and corrected before publication.

| Finding | Correction and verification |
| --- | --- |
| Malformed vault IDs could fail search; missing original text shared the null-text error. | Skip out-of-contract string IDs, keep malformed values distinct, and test missing versus null document text. |
| A malformed retain receipt or read response lost known HTTP status. | Preserve status and valid Retry-After through response validation, with regression fixtures. |
| Credentials in lookup inputs or malformed MCP frames could reach upstream or SDK output. | Reject configured-credential values before network access, sanitize protocol error fields and logs, and exercise both transports, including a short development key. |
| Installed command lacked a repeatable stdio discovery check. | Add an official SDK subprocess test using the installed command. |

Both reviewers reported no remaining material findings on the corrected implementation. The repository's 500-line and type-ignore ratchets then required splitting the test modules and typing the SDK registration boundary; the full 83-case suite and strict type check passed after those changes. Retention-policy line coverage is 100%.
