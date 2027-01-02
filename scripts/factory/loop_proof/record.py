"""Turn one finished run into the record that the repository keeps."""

from __future__ import annotations

import json
from collections import Counter
from typing import TYPE_CHECKING

from scripts.factory.loop_proof import agents
from scripts.factory.loop_proof.sandbox import HOST_HOME, REMOVED

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.fake_github.store import Item
    from scripts.factory.loop_proof.run_evidence import Evidence
    from scripts.factory.loop_proof.score import Verdict

KEPT = 1500
USED = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")


def redact(text: str) -> str:
    """Remove the gateway's address and credential, and the name of the host's home.

    Returns:
        The text that may be committed.
    """
    for value in filter(None, agents.gateway().values()):
        text = text.replace(value, REMOVED)
    return text.replace(str(HOST_HOME), "~")


def usage(chain: Chain) -> dict[str, dict[str, float]]:
    """Add up the tokens of every agent of the run.

    Returns:
        The counts by model.
    """
    totals: dict[str, Counter[str]] = {}
    for row in chain.log:
        spent = row.get("tokens") or []
        for answer in spent if isinstance(spent, list) else [spent]:
            for model, counts in answer.items():
                kept = {name: counts[name] for name in USED if name in counts}
                totals.setdefault(model, Counter()).update(kept)
    return {model: dict(counts) for model, counts in totals.items()}


# A cut through a private value leaves a part that ``redact`` cannot find, so ``redact`` is first.


def _steps(chain: Chain) -> list[Item]:
    rows = []
    for row in chain.log:
        cut: Item = {name: redact(row[name])[-KEPT:] for name in ("out", "err") if name in row}
        rows.append({name: value for name, value in (row | cut).items() if name != "tokens"})
    return rows


def _items(chain: Chain) -> list[Item]:
    return [
        {
            "number": item["number"],
            "kind": "pull request" if item["pr"] else "issue",
            "title": item["title"],
            "state": item["state"],
            "labels": item["labels"],
            "body": redact(item["body"])[: KEPT * 2],
            "comments": [redact(comment["body"])[: KEPT * 2] for comment in item["comments"]],
        }
        for item in chain.box.store().items()
    ]


def page(record: Item) -> str:
    """Give each entry of a field one line, because a file over 500 lines fails a ratchet.

    Returns:
        The record as JSON text.
    """
    fields = []
    for name, value in record.items():
        text = json.dumps(value)
        if value and isinstance(value, dict):
            rows = [f"{json.dumps(key)}: {json.dumps(entry)}" for key, entry in value.items()]
            text = "{\n  " + ",\n  ".join(rows) + "\n }"
        elif value and isinstance(value, list):
            text = "[\n  " + ",\n  ".join(json.dumps(entry) for entry in value) + "\n ]"
        fields.append(f" {json.dumps(name)}: {text}")
    return "{\n" + ",\n".join(fields) + "\n}\n"


def write(path: Path, head: Item, chain: Chain, end: tuple[Evidence, Verdict]) -> None:
    """Replace the record in one step, so that a failed write leaves the earlier one."""
    evidence, verdict = end
    facts = evidence._asdict()
    facts["findings"] = [finding._asdict() for finding in evidence.findings]
    facts["pulls"] = [pull._asdict() for pull in evidence.pulls]
    whole = {
        **head,
        **verdict._asdict(),
        "evidence": facts,
        "tokens": usage(chain),
        "items": _items(chain),
        "steps": _steps(chain),
    }
    draft = path.with_suffix(".tmp")
    # The private values are plain text, so they must go before the text becomes ASCII.
    clean = json.loads(redact(json.dumps(whole, ensure_ascii=False, default=str)))
    draft.write_text(page(clean), encoding="utf-8")
    draft.replace(path)
