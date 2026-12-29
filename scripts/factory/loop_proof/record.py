"""Turn one finished run into the record that the repository keeps."""

from __future__ import annotations

import json
from collections import Counter
from typing import TYPE_CHECKING

from scripts.factory.loop_proof import agents
from scripts.factory.loop_proof.sandbox import HOST_HOME

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.evidence import Evidence
    from scripts.factory.loop_proof.fake_github.store import Item
    from scripts.factory.loop_proof.score import Verdict

KEPT = 1500
USED = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")


def redact(text: str) -> str:
    """Remove the gateway's address and credential, and the name of the host's home.

    Returns:
        The text that may be committed.
    """
    for value in agents.gateway().values():
        text = text.replace(value, "[removed]")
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


def _steps(chain: Chain) -> list[Item]:
    rows = []
    for row in chain.log:
        cut: Item = {name: row[name][-KEPT:] for name in ("out", "err") if name in row}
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
            "body": item["body"][: KEPT * 2],
            "comments": [comment["body"][: KEPT * 2] for comment in item["comments"]],
        }
        for item in chain.box.store().items()
    ]


def write(path: Path, head: Item, chain: Chain, end: tuple[Evidence, Verdict]) -> None:
    """Write the record. Mode ``x`` stops with an error when an earlier run has that name."""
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
    path.parent.mkdir(parents=True, exist_ok=True)
    text = redact(json.dumps(whole, indent=1, ensure_ascii=False, default=str))
    with path.open("x", encoding="utf-8") as out:
        out.write(text + "\n")
