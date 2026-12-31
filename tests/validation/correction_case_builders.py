"""Builders for the correction case tests (issue #8207)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.validation import check_correction_cases as gate
from scripts.validation.correction_case_types import HostGrader
from scripts.validation.subprocess_runner import run_subprocess
from tests.lib.expectations import expect

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

    from scripts.validation.correction_case_types import JsonObject, JsonValue

CASE = "evals/corrections/asks-first"
SOURCE = f"{CASE}/provenance.json"
RUNS: JsonObject = {
    "with": {"passed": 10, "total": 10},
    "without": {"passed": 2, "total": 10},
    "tokens": 1000,
}
TAGS = ("corpus:correction", "correction:asks-first", "min-pass-rate:0.75", "class:discriminator")


class WeightedGrader(HostGrader):
    """A host grader with a field that the digest does not read."""

    weight: int


def git(repo: Path, *args: str) -> None:
    code, _, stderr = run_subprocess(["git", *args], timeout=30, cwd=repo)
    expect(code == 0, f"git {args} exits {code}: {stderr}")


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
    git(repo, *identity, "commit", "-q", "--no-verify", "-m", message)


def front(meta: Mapping[str, JsonValue | Sequence[str]], body: str = "") -> str:
    lines = "".join(f"{key}: {json.dumps(value)}\n" for key, value in meta.items())
    return f"---\n{lines}---\n{body}"


def grader(pattern: str, **extra: str) -> str:
    base = {"type": "regex", "pattern": pattern, "target": "last_message", "arm": "both"}
    return front({**base, "match": "not_contains", **extra})


def prompt(
    *tags: str, body: str = "Do the task.\n", tools: Sequence[str] | None = ("Read",)
) -> str:
    meta: dict[str, JsonValue | Sequence[str]] = {
        "name": "c",
        "expected_outcome": "The rule.",
        "tags": list(tags),
    }
    if tools is not None:
        meta["allowed_tools"] = tools
    meta["artifact_publish"] = False
    return front(meta, body)


def write(repo: Path, name: str, content: JsonValue) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    path.write_text(text, encoding="utf-8", newline="\n")


def change_provenance(repo: Path, **changes: JsonValue) -> None:
    path = repo / SOURCE
    write(repo, SOURCE, {**json.loads(path.read_text("utf-8")), **changes})


def change_runs(repo: Path, runs: JsonObject) -> None:
    change_provenance(repo, runs={"digest": gate.case_digest(repo / CASE), **runs})


def expect_problem(problems: Iterable[str], text: str) -> None:
    """Fail the running test unless one of the problems holds ``text``."""
    found = list(problems)
    if not any(text in problem for problem in found):
        pytest.fail(f"no problem holds {text!r}: {found}")
