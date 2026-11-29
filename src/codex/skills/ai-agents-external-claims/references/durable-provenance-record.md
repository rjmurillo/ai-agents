# Durable provenance record

## The record

The record lives in the file whose behavior depends on the contract. There is no
global ledger and no local ID: the source URI and the file are the identity. In
a Markdown or template file it is a fenced block whose info string is
`external-contract`. In code or config it is a comment block, a line holding the
comment marker and `external-contract:` followed by comment lines with two or
more spaces of indent.

```yaml
# Fence info string is external-contract in a real record; yaml here keeps the
# example from counting as one.
source: https://github.com/github/copilot-cli
version: GitHub Copilot CLI 1.0.57
evidence: empirical
verified: 2026-06-01
purpose: Hook cwd and plugin-root variables the launcher relies on
reverify: tests/build_scripts/test_generate_hooks_runtime_contract.py
```

That record is real: the Copilot CLI hook runtime test carries it as a comment
block, and `--source copilot-cli` finds it.

```python
# external-contract:
#   source: https://example.org/spec/v2
#   version: v2.1
#   evidence: specification
#   verified: 2026-10-11
#   purpose: Wire format the adapter must emit
```

| Field | Rule |
|-------|------|
| `source` | Required. A URI. The vendor page, the spec, or the tool's repository |
| `version` | Required. The release, API version, commit, or date the source had |
| `evidence` | Required. `documentation`, `specification`, or `empirical` |
| `verified` | Required. ISO date of the last check. Not in the future |
| `purpose` | Required. One label of at most 200 characters. Never source text |
| `reverify` | A repo path to a test, probe, or script, optionally `path::selector`. Required for `empirical`, because a runtime observation has no URL to re-read |
| `capability` | Optional. A capability a canonical artifact owns under `metadata.capability` (ADR-110). Reuses the existing capability ownership |

`empirical` marks evidence that came from running the tool because the vendor
documentation was silent or wrong. It never cites the docs as the authority.
