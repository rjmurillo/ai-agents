"""A row of a run, and a stand-in for the GitHub command."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def row(verdict: str = "pass", *issues: int, evidence: str = "it broke") -> dict[str, Any]:
    checks = [{"id": "c", "condition": "a restart", "verdict": verdict, "evidence": evidence}]
    return {
        "pr": 9,
        "merge": "a" * 40,
        "issues": list(issues),
        "verdict": verdict,
        "checks": checks if verdict != "uncovered" else [],
        "definitions_from": "b" * 40,
        "seconds": 4.0,
    }


class FakeGh:
    """Record each ``gh`` call and answer the reads."""

    def __init__(self, answer: str = "[]") -> None:
        self.calls: list[tuple[str, ...]] = []
        self.answer = answer
        self.bodies: list[str] = []

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        if "--body-file" in args:
            self.bodies.append(Path(args[-1]).read_text(encoding="utf-8"))
        return self.answer

    def writes(self) -> list[tuple[str, ...]]:
        return [call[:3] for call in self.calls if call[0] == "issue"]
