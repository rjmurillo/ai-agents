"""A fake github script runner and body helpers shared by the friction skill tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.skills.friction.friction_bodies import VALID_MEASURED
from tests.skills.friction.skill_modules import file_issue, gh_runner

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def envelope(data: dict) -> str:
    return json.dumps({"Success": True, "Data": data, "Error": None})


class FakeRunner:
    """Record each call and answer from a per-script reply table."""

    def __init__(self, relationships: dict | None = None, labels: list[str] | None = None) -> None:
        self.calls: list[tuple[str, list[str]]] = []
        default: dict = {"blocked_by": [], "parent": None}
        self.relationships = relationships if relationships is not None else default
        self.labels = labels or []
        self.issue_state = "OPEN"
        self.missing_labels: set[str] = set()
        self.fail: dict[str, gh_runner.RunResult] = {}

    def __call__(self, script: str, args: Sequence[str]) -> gh_runner.RunResult:
        self.calls.append((script, list(args)))
        if script in self.fail:
            return self.fail[script]
        if script == "new_issue.py" and self._names_a_missing_label(args):
            # The real script creates the issue, then its gh issue edit step fails.
            return gh_runner.RunResult(3, "", "label not found")
        replies: dict = {
            "new_issue.py": {"number": 42, "url": "https://example/42"},
            "set_issue_labels.py": {"applied": True},
            "set_issue_relationship.py": {"status": "linked"},
            "get_issue_relationships.py": self.relationships,
            "get_issue_context.py": {
                "number": 7,
                "state": self.issue_state,
                "labels": self.labels,
                "body": "b",
            },
        }
        return gh_runner.RunResult(0, envelope(replies[script]), "")

    def _names_a_missing_label(self, args: Sequence[str]) -> bool:
        if "--labels" not in args:
            return False
        return bool(set(args[list(args).index("--labels") + 1].split(",")) & self.missing_labels)

    def scripts(self) -> list[str]:
        return [script for script, _ in self.calls]

    def args_for(self, script: str) -> list[str]:
        return next(args for name, args in self.calls if name == script)


def write_body(tmp_path: Path, text: str) -> str:
    path = tmp_path / "body.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


TEST_MILESTONE = "test-milestone"
MILESTONE = ["--milestone", TEST_MILESTONE]


def file_with(tmp_path: Path, runner: FakeRunner, *extra: str, body: str = VALID_MEASURED) -> int:
    """Run the gate with a milestone unless the caller passes its own."""
    milestone = [] if "--milestone" in extra else MILESTONE
    return file_issue.main(
        ["--title", "T", "--body-file", write_body(tmp_path, body), *milestone, *extra],
        runner=runner,
    )


def blocker_nodes(count: int) -> list[dict]:
    return [{"number": n, "state": "OPEN"} for n in range(1, count + 1)]
