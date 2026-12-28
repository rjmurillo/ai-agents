"""Check one merged pull request against the definitions that cover it (issue #8520)."""

from __future__ import annotations

import json
import re
import time
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

from scripts.recheck.definitions import (
    SCHEDULED,
    Definition,
    changed_files,
    covered,
    deleted_files,
    load_definitions,
    stopped_files,
    trusted_commit,
)
from scripts.recheck.steps import run_definition
from scripts.recheck.tools import OutsideError, gh, git

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from scripts.recheck.steps import StepResult

PASS, FAIL = "pass", "fail"
#: The merge failed, and the tip of ``main`` does not fail any more.
FIXED = "fixed-since"
#: Something is wrong or not measured, and the recheck cannot say that the merge did it.
NEEDS_PERSON = "needs-person"
#: The same check fails on the parent of the merge, so this change did not break it.
BROKEN_BEFORE = "broken-before"
#: The scheduled run that would show the result did not happen yet.
PENDING = "pending"
#: No definition can run on this change. It is not a pass.
UNCOVERED = "uncovered"
#: The recheck of this merge stopped before it had a verdict.
ERROR = "error"
#: The worst comes first.
ORDER = (FAIL, FIXED, NEEDS_PERSON, BROKEN_BEFORE, PASS, PENDING)

#: What Python prints when a command does not find a module.
MISSING_MODULE = re.compile(r"No module named '([\w.]+)'")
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

    A run also holds the other merges of that day and depends on the outside world. So a
    failed run is a question for a person, not a verdict on this merge.
    """
    path = (
        f"repos/{{owner}}/{{repo}}/actions/workflows/{definition.workflow}/runs"
        f"?event=schedule&branch=main&status=completed&per_page={RUNS_READ}"
    )
    runs = sorted(json.loads(gh("api", path))["workflow_runs"], key=lambda run: run["created_at"])
    after = [
        run
        for run in runs
        if run["created_at"] >= merge.merged_at and contains(repo, run["head_sha"], merge.commit)
    ]
    if not after:
        return {"verdict": PENDING, "evidence": "no scheduled run finished after the merge"}
    judged = [run for run in after if run["conclusion"] in JUDGED]
    if not judged:
        ends = f"{after[-1]['html_url']} ended {after[-1]['conclusion']}"
        evidence = f"none of {len(after)} finished runs after the merge has a result; {ends}"
        return {"verdict": NEEDS_PERSON, "evidence": evidence}
    evidence = f"{judged[0]['html_url']} ended {judged[0]['conclusion']}"
    if judged[0]["conclusion"] == SUCCESS:
        return {"verdict": PASS, "evidence": evidence}
    before = [
        run for run in runs if run["created_at"] < merge.merged_at and run["conclusion"] in JUDGED
    ]
    if not before:
        return {"verdict": PENDING, "evidence": f"{evidence}; no earlier run to compare with"}
    if before[-1]["conclusion"] != SUCCESS:
        return {"verdict": BROKEN_BEFORE, "evidence": evidence}
    evidence += f"; {before[-1]['html_url']} passed before the merge"
    return {"verdict": NEEDS_PERSON, "evidence": evidence}


def shown(results: Iterable[StepResult]) -> str:
    """Return one line of evidence per step."""
    return "\n".join(f"{item.name}: {'; '.join(item.problems)}" for item in results)


def lacks_module(item: StepResult, deleted: Iterable[str]) -> bool:
    """Say whether a step failed on a module that this environment can lack.

    Some commands need the installed project or an extra that the recheck does not install.
    It cannot tell such a command from one that lost its own path setup. A module that the
    merge deleted is another matter: the merge broke that import.
    """
    names = [name for problem in item.problems for name in MISSING_MODULE.findall(problem)]
    places = [f"/{name.replace('.', '/')}" for name in names]
    return bool(names) and not any(
        f"/{path}".endswith(f"{place}.py") or f"{place}/" in f"/{path}"
        for path in deleted
        for place in places
    )


def signature(item: StepResult) -> tuple[str, ...]:
    """Return how a step failed: what it expected, and the last line that it printed."""
    return (*item.problems[:-1], item.problems[-1].splitlines()[-1])


def blame(
    broke: list[StepResult], unknown: list[StepResult], deleted: Iterable[str]
) -> dict[str, Any]:
    """Judge new failures that the tip still has.

    Args:
        broke: The steps that passed on the parent and failed on the merge.
        unknown: The steps that failed on the merge and that the parent does not have.
        deleted: The files that the merge deleted.
    """
    if clear := [item for item in broke if not lacks_module(item, deleted)]:
        return {"verdict": FAIL, "evidence": shown(clear)}
    if broke:
        evidence = f"this environment can lack a module that the step needs\n{shown(broke)}"
        return {"verdict": NEEDS_PERSON, "evidence": evidence}
    evidence = f"the parent has no such step to compare with\n{shown(unknown)}"
    return {"verdict": NEEDS_PERSON, "evidence": evidence}


def check_steps(
    run: Callable[[str], list[StepResult]],
    commit: str,
    tip: str,
    *,
    stopped: bool = False,
    deleted: Iterable[str] = (),
) -> dict[str, Any] | None:
    """Run a definition on the merge; when a step fails, also on its parent and on the tip.

    The merge gets the blame only when the step passed on the parent, failed on the merge,
    and still fails the same way on the tip.

    Args:
        run: Runs the definition on a commit; no result means that it does not apply there.
        commit: The merge.
        tip: The commit that ``main`` is at now.
        stopped: The definition ran a file on the parent that it does not run on the merge.
        deleted: The files that the merge deleted.

    Returns:
        The check, or None when the definition applies neither to the merge nor its parent.
    """
    results = run(commit)
    found: dict[str, Any] = {"steps": len(results)}
    failed = [item for item in results if item.problems]
    if results and not failed and not stopped:
        return {"verdict": PASS, "evidence": f"{len(results)} steps passed"} | found
    before = {item.name: bool(item.problems) for item in run(f"{commit}^1")}
    gone = sorted(before.keys() - {item.name for item in results})
    lost = "since the merge, this check does not run: " + ", ".join(gone)
    if not failed:
        if gone:
            return {"verdict": NEEDS_PERSON, "evidence": lost} | found
        passed = {"verdict": PASS, "evidence": f"{len(results)} steps passed"} | found
        return passed if results else None
    broke = [item for item in failed if before.get(item.name) is False]
    unknown = [item for item in failed if item.name not in before]
    if not broke and not unknown:
        if gone:
            evidence = f"{lost}\n{shown(failed)}"
            return {"verdict": NEEDS_PERSON, "evidence": evidence} | found
        return {"verdict": BROKEN_BEFORE, "evidence": shown(failed)} | found
    now = {item.name: signature(item) for item in run(tip) if item.problems}
    same = [item for item in failed if now.get(item.name) == signature(item)]
    still = [item for item in broke if item in same]
    new = [item for item in unknown if item in same]
    if still or new:
        return blame(still, new, deleted) | found
    if other := [item for item in broke + unknown if item.name in now]:
        evidence = f"these steps fail in another way at {tip[:12]}\n{shown(other)}"
        return {"verdict": NEEDS_PERSON, "evidence": evidence} | found
    evidence = f"these steps do not fail at {tip[:12]}\n{shown(broke or unknown)}"
    return {"verdict": FIXED if broke else NEEDS_PERSON, "evidence": evidence} | found


def overall(checks: list[dict[str, Any]]) -> str:
    """Return the verdict of a merge: one failure fails it, and no check is not a pass."""
    found = {check["verdict"] for check in checks}
    return next((verdict for verdict in ORDER if verdict in found), UNCOVERED)


def check_merge(repo: Path, merge: Merge, tip: str, scratch: Path | None = None) -> dict[str, Any]:
    """Recheck one merge with the definitions its author could not change."""
    started = time.monotonic()
    files = changed_files(repo, merge.commit)
    deleted = deleted_files(repo, merge.commit)
    source = trusted_commit(repo, merge.commit, tip)
    now = git(repo, "rev-parse", "--verify", f"{tip}^{{commit}}").strip()
    checks = []
    for definition in load_definitions(repo, source):
        hit = covered(definition, files)
        if not hit:
            continue
        clock = time.monotonic()
        found = (
            check_scheduled(definition, repo, merge)
            if definition.kind == SCHEDULED
            else check_steps(
                partial(run_definition, definition, repo, files=hit, scratch=scratch),
                merge.commit,
                now,
                stopped=bool(stopped_files(definition, repo, merge.commit, hit)),
                deleted=deleted,
            )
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
