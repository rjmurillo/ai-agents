"""The case files: what the agent gets, which route is dead, and what done looks like."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from ..workflow_value.wv_types import Doc, HarnessError

FOLDER = Path(__file__).parent / "cases"
CORPUS = Path(__file__).parent / "corpus.json"


class Case(NamedTuple):
    """One case. `body` is the decoded case file."""

    id: str
    signature: str
    body: Doc

    @property
    def budget(self) -> int:
        """Return the call budget: a fixed multiple of the calls of the reference route.

        Returns:
            The number of tool calls.
        """
        rule = settings()["budget"]
        return int(rule["times"] * len(self.body["solution"]) + rule["plus"])

    @property
    def version(self) -> str:
        """Name this version of the case. A new count in `source` does not change it.

        Returns:
            The first 12 characters of a SHA-256.
        """
        body = {key: value for key, value in self.body.items() if key != "source"}
        text = json.dumps(body, sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:12]

    @property
    def held_out(self) -> bool:
        """Tell whether the case is held out. The signature decides, so no failure is on both sides.

        Returns:
            True when the SHA-256 of the signature is an even number.
        """
        return int(hashlib.sha256(self.signature.encode()).hexdigest(), 16) % 2 == 0


def pick(cases: list[Case], split: str) -> list[Case]:
    """Return the cases of one split.

    Returns:
        The cases of `dev` or `held-out`, or each case for `all`.
    """
    return [case for case in cases if split == "all" or case.held_out == (split == "held-out")]


def settings() -> Doc:
    """Read the frozen settings.

    Returns:
        The decoded `corpus.json`.
    """
    found: Doc = json.loads(CORPUS.read_text(encoding="utf-8"))
    return found


def load(folder: Path = FOLDER) -> list[Case]:
    """Read every case file.

    Returns:
        The cases, in name order.

    Raises:
        HarnessError: When a file lacks a field or its name differs from its id.
    """
    out = []
    for path in sorted(folder.glob("*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        lacks = {
            "id",
            "signature",
            "source",
            "prompt",
            "files",
            "tools",
            "dead",
            "goal",
            "solution",
        } - set(body)
        if lacks or body["id"] != path.stem:
            msg = f"{path.name}: missing {sorted(lacks)}" if lacks else f"{path.name}: wrong id"
            raise HarnessError(msg)
        out.append(Case(body["id"], body["signature"], body))
    return out
