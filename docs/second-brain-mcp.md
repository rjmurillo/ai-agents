# Second-brain MCP server

Give MCP clients direct access to existing Hindsight memory and the remote Obsidian vault. The server has no durable state. Hindsight supplies all memory, extraction, reflection and stored vault documents.

## Install and configure

You need an existing Hindsight API endpoint, its API key, and Python 3.14 or later. Install the optional `second-brain` extra from an ai-agents checkout:

```sh
uv sync --extra second-brain
uv run --extra second-brain second-brain-mcp --help
```

Set `HINDSIGHT_API_URL` to your Hindsight API base URL and make `HINDSIGHT_API_KEY` available through your environment or secret manager. The server requires both values. The URL uses HTTPS, except for a loopback test endpoint. Keep the key outside source control and command-line arguments.

`HINDSIGHT_TIMEOUT_SECONDS` sets the total deadline for each tool. Default 60 seconds, allowed range 5 to 180. Configure the client to wait longer than that deadline.

### Connect with stdio

Configure your MCP client to launch `uv` in the checkout. The following is a typical MCP configuration for a command-launching client:

```json
{
  "mcpServers": {
    "second-brain": {
      "command": "uv",
      "args": [
        "run", "--directory", "/path/to/ai-agents",
        "--extra", "second-brain", "second-brain-mcp"
      ],
      "env": {"HINDSIGHT_API_URL": "https://hindsight.example"}
    }
  }
}
```

Supply `HINDSIGHT_API_KEY` using your client's secret mechanism or an environment-injecting launcher. The server exposes six tools. The same configuration works for any client that supports stdio MCP.

### Connect with Streamable HTTP

Run the optional stateless HTTP listener:

```sh
uv run --extra second-brain second-brain-mcp --transport http --port 8765
```

The MCP endpoint is `http://127.0.0.1:8765/mcp`. Bind is restricted to loopback. For remote use, route an existing HTTPS ingress on the same host to the listener. Configure your MCP client for Streamable HTTP at that HTTPS endpoint with the `Authorization: Bearer <key>` header, using the existing Hindsight key as its secret. The server authenticates every request and issues no session ID.

By default, clients may omit Origin. If a client supplies Origin, start the server with `--allowed-origin https://client.example` for each approved origin. The server rejects other origins. HTTP bodies have a 64 KiB limit. Configure ingress and client logs to omit credentials.

Clients that require OAuth discovery or cannot supply an authorization header need a different authentication integration. The server provides the shared-key profile described here.

## Use the tools

| Tool | Use |
| --- | --- |
| `recall` | Find facts in an explicit bank. Default types `world` and `experience`, low budget, 512 content tokens. |
| `reflect` | Ask for a generated answer with source references. Uses the same type and budget defaults. |
| `retain` | Submit one verified fact with a source reference and caller-generated operation UUID. |
| `retain_status` | Check the status of an async retain by bank and operation UUID. |
| `vault_search` | Find remote Obsidian documents using semantic recall. |
| `vault_read` | Read original stored Markdown by exact document ID with pagination. |

### Select a bank

`hermes` is the shared personal bank. The personal aliases `muse`, `grok`, and `grok-bot::*` resolve to `hermes`. Use the exact bank name for any other collection. The server checks the existing canonical bank before each operation. `obsidian` is the remote vault mirror; vault tools select it automatically.

For example, pass the following arguments to `recall` for a low-cost lookup:

```json
{"bank":"hermes","query":"prior decisions about orchestration","max_tokens":128}
```

Each fact includes its stable ID, type, and available document and chunk references. To include consolidated observations, use `"fact_types":["world","experience","observation"]`.

### Find and read a vault document

Call `vault_search` with a topic query:

```json
{"query":"Open Knowledge Format wiki schema","max_tokens":256}
```

Use a returned `document_id` in `vault_read`. A known path works directly:

```json
{"document_id":"wiki/wiki-schema.md","max_chars":512}
```

If `next_offset` is non-null, call again with that value as `offset` and the previous response's `content_hash` as `expected_content_hash`. The server rejects a different revision. Restart at offset zero if this happens. Search excerpts come from extracted memory; the read tool returns the remote original text. The mirror may lag the local vault.

### Retain a verified fact

The caller must already have authority to write the selected bank. Vault writes belong to the existing Markdown ingest process. The retain tool accepts one bounded fact and a source reference, and rejects detectable credentials, codes, card or account numbers, private health measurements and raw instructions. The caller verifies the fact and authorizes the write under existing fleet rules before setting `verified` to `true`.

Example arguments (illustrative; these do not perform a write by themselves):

```json
{
  "bank": "hermes",
  "text": "The team uses small reviewable changes.",
  "source": "decision:example",
  "operation_id": "12345678-1234-4234-8234-123456789abc",
  "verified": true
}
```

Generate a new UUID for each fact. Preserve that UUID and the same canonical bank, text and source for any manual recovery. A response with `state=accepted` indicates submission. Call `retain_status` with the bank and UUID to confirm completion. If status is `not_found` or the submission reports an unknown outcome, the operation may have expired or may never have been accepted. Check upstream status before considering a resubmission. Reusing a UUID after upstream expiry can queue new work.

## Results and failures

Each tool returns one compact JSON content block, bounded to 24 KiB of UTF-8 JSON. The server marks shortened or omitted results. `isError=true` indicates a tool failure; the JSON contains an `error.code` and a safe message. Auth, quota, timeout, missing resources, revision changes and uncertain retain outcomes are distinct. Hindsight HTTP status and valid Retry-After information are provided when available. The server makes no automatic retry or background paid request.

The existing key gives its holder Hindsight access. Use the server with trusted clients. The retention filter detects known patterns and rejects those writes; it cannot establish trust or recognize every secret in arbitrary language.

See the [product specification](../.project-toolkit/specs/SPEC-second-brain-mcp.md) for the full contract and design evidence.
