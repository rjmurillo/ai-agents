"""Check one merged pull request against the definitions that cover it (issue #8520)."""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any, NamedTuple

from scripts.recheck.definitions import (
    SCHEDULED,
    Definition,
    changed_files,
    covered,
    load_definitions,
    trusted_commit,
)
from scripts.recheck.steps import run_definition
from scripts.recheck.tools import OutsideError, gh, git

if TYPE_CHECKING:
    from pathlib import Path

PASS, FAIL = "pass", "fail"
#: The same check fails on the parent of the merge, so this change did not break it.
BROKEN_BEFORE = "broken-before"
#: The scheduled run that would show the result did not happen yet.
PENDING = "pending"
#: No definition can run on this change. It is not a pass.
UNCOVERED = "uncovered"

RUNS_READ = 100
SUCCESS = "success"
#: A cancelled or skipped run says nothing about the change.
JUDGED = (SUCCESS, "failure", "timed_out", "startup_failure")


class Merge(NamedTuple):
    """One merged pull request."""

    pr: int
    commit: str
    merged_at: str
    issues: tuple[int, ...] = ()


def contains(repo: Path, tip: str, commit: str) -> bool:
    """Say whether a commit is in the history of another; an unknown tip is not."""
    try:
        return git(repo, "merge-base", tip, commit).strip() == commit
    except OutsideError:
        return False


def check_scheduled(definition: Definition, repo: Path, merge: Merge) -> dict[str, Any]:
    """Judge the first finished scheduled run on ``main`` that contains the merge.

    A failed run counts against the merge only when the scheduled run before it passed.
    """
    path = (
        f"repos/{{owner}}/{{repo}}/actions/workflows/{definition.workflow}/runs"
        f"?event=schedule&branch=main&status=completed&per_page={RUNS_READ}"
    )
    listed = json.loads(gh("api", path))["workflow_runs"]
    runs = sorted(
        (run for run in listed if run["conclusion"] in JUDGED), key=lambda run: run["created_at"]
    )
    after = [
        run
        for run in runs
        if run["created_at"] >= merge.merged_at and contains(repo, run["head_sha"], merge.commit)
    ]
    if not after:
        return {"verdict": PENDING, "evidence": "no scheduled run finished after the merge"}
    first = after[0]
    before = [run for run in runs if run["created_at"] < merge.merged_at]
    evidence = f"{first['html_url']} ended {first['conclusion']}"
    if first["conclusion"] == SUCCESS:
        return {"verdict": PASS, "evidence": evidence}
    if not before:
        return {"verdict": PENDING, "evidence": f"{evidence}; no earlier run to compare with"}
    if before[-1]["conclusion"] != SUCCESS:
        return {"verdict": BROKEN_BEFORE, "evidence": evidence}
    return {"verdict": FAIL, "evidence": f"{evidence}; {before[-1]['html_url']} passed before it"}


def check_steps(
    definition: Definition, repo: Path, merge: Merge, files: list[str], scratch: Path | None
) -> dict[str, Any] | None:
    """Run a definition's steps on the merge, and on its parent when they fail."""
    results = run_definition(definition, repo, merge.commit, files, scratch)
    if not results:
        return None
    failed = {item.name: item for item in results if item.problems}
    if not failed:
        return {"verdict": PASS, "evidence": f"{len(results)} steps passed", "steps": len(results)}
    before = {
        item.name
        for item in run_definition(definition, repo, f"{merge.commit}^1", files, scratch)
        if item.problems
    }
    new = [item for name, item in failed.items() if name not in before]
    return {
        "verdict": FAIL if new else BROKEN_BEFORE,
        "evidence": "\n".join(
            f"{item.name}: {'; '.join(item.problems)}" for item in (new or failed.values())
        ),
        "steps": len(results),
    }


def overall(checks: list[dict[str, Any]]) -> str:
    """Return the verdict of a merge: one failure fails it, and no check is not a pass."""
    found = {check["verdict"] for check in checks}
    return next(
        (verdict for verdict in (FAIL, BROKEN_BEFORE, PASS, PENDING) if verdict in found), UNCOVERED
    )


def check_merge(repo: Path, merge: Merge, tip: str, scratch: Path | None = None) -> dict[str, Any]:
    """Recheck one merge with the definitions its author could not change."""
    started = time.monotonic()
    files = changed_files(repo, merge.commit)
    source = trusted_commit(repo, merge.commit, tip)
    checks = []
    for definition in load_definitions(repo, source):
        hit = covered(definition, files)
        if not hit:
            continue
        clock = time.monotonic()
        found = (
            check_scheduled(definition, repo, merge)
            if definition.kind == SCHEDULED
            else check_steps(definition, repo, merge, hit, scratch)
        )
        if found is not None:
            checks.append(
                {"id": definition.id, "condition": definition.condition}
                | found
                | {"seconds": round(time.monotonic() - clock, 1)}
            )
    return {
        "pr": merge.pr,
        "merge": merge.commit,
        "merged_at": merge.merged_at,
        "issues": list(merge.issues),
        "definitions_from": source,
        "verdict": overall(checks),
        "checks": checks,
        "seconds": round(time.monotonic() - started, 1),
    }
