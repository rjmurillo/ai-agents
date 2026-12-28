"""Check one merged pull request against the definitions that cover it (issue #8520)."""

from __future__ import annotations

import json
import re
import time
from functools import partial
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple

from scripts.recheck.definitions import (
    SCHEDULED,
    Definition,
    changed_files,
    covered,
    gone_modules,
    load_definitions,
    replaced,
    stopped_files,
    trusted_commit,
)
from scripts.recheck.steps import run_definition
from scripts.recheck.tools import OutsideError, collected, gh, git, raise_joined, redacted

if TYPE_CHECKING:
    from collections.abc import Callable, Container, Iterable, Mapping
    from pathlib import Path

    from scripts.recheck.rows import Check, Judgment, Row, ScheduledRun
    from scripts.recheck.steps import StepResult

PASS, FAIL = "pass", "fail"
#: A scheduled run can pass a merge and never fail it, so such a pass has its own name.
RUN_ONLY = "scheduled-run-only"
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
#: An address, a hash, a time, or a process id. A count or an HTTP status is a result.
VARIES = re.compile(r"0x[0-9a-fA-F]+|\b(?=[a-f]*\d)[0-9a-f]{8,}\b|\d+\.\d+|\d{4,}")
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
    """
    Returns:
        Whether a commit is in the history of another; an unknown tip is not.
    """
    try:
        return git(repo, "merge-base", tip, commit).strip() == commit
    except OutsideError:
        return False


def check_scheduled(definition: Definition, repo: Path, merge: Merge) -> Judgment:
    """Judge the first finished scheduled run on ``main`` that contains the merge.

    A run also holds the other merges of that day and depends on the outside world. So a
    failed run is a question for a person, not a verdict on this merge.

    Returns:
        The verdict and its evidence.
    """
    path = (
        f"repos/{{owner}}/{{repo}}/actions/workflows/{definition.workflow}/runs"
        f"?event=schedule&branch=main&status=completed&per_page={RUNS_READ}"
    )
    listed: list[ScheduledRun] = json.loads(gh("api", path))["workflow_runs"]
    runs = sorted(listed, key=itemgetter("created_at"))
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
        return {"verdict": NEEDS_PERSON, "evidence": f"{evidence}; no earlier run to compare with"}
    if before[-1]["conclusion"] != SUCCESS:
        return {"verdict": BROKEN_BEFORE, "evidence": evidence}
    evidence += f"; {before[-1]['html_url']} passed before the merge"
    return {"verdict": NEEDS_PERSON, "evidence": evidence}


def shown(results: Iterable[StepResult]) -> str:
    """
    Returns:
        One line of evidence per step.
    """
    return "\n".join(f"{item.name}: {'; '.join(item.problems)}" for item in results)


def lacks_module(item: StepResult, gone: Container[str]) -> bool:
    """Tell a module that this environment lacks from an import that the merge broke.

    Some commands need the installed project or an extra that the recheck does not install.
    It cannot tell such a command from one that lost its own path setup. A module that the
    merge removed is another matter: the merge broke that import.

    Returns:
        Whether a step failed on a module that this environment can lack.
    """
    names = [name for problem in item.problems for name in MISSING_MODULE.findall(problem)]
    return bool(names) and not any(name in gone for name in names)


def signature(item: StepResult) -> tuple[str, ...]:
    """Reduce a failed step to the parts that stay the same in each run.

    A process id, an address, or a time differs in each run, so a long number or one with
    a decimal point does not count. A short one does: 3 results are not 1 result, and
    HTTP 401 is not HTTP 500.

    Returns:
        How a step failed: what it expected, and the last line that it printed.
    """
    last = item.problems[-1].splitlines()[-1]
    return (*item.problems[:-1], VARIES.sub("#", last))


def blame(
    broke: list[StepResult], unknown: list[StepResult], gone: Container[str]
) -> list[Judgment]:
    """Judge new failures that the tip still has.

    Args:
        broke: The steps that passed on the parent and failed on the merge.
        unknown: The steps that failed on the merge and that the parent does not have.
        gone: The names of the modules that the merge removed.

    Returns:
        A verdict and its evidence for each kind of failure.
    """
    found: list[Judgment] = []
    if clear := [item for item in broke if not lacks_module(item, gone)]:
        found.append({"verdict": FAIL, "evidence": shown(clear)})
    if lacking := [item for item in broke if lacks_module(item, gone)]:
        evidence = f"this environment can lack a module that the step needs\n{shown(lacking)}"
        found.append({"verdict": NEEDS_PERSON, "evidence": evidence})
    if unknown:
        evidence = f"the parent has no such step to compare with\n{shown(unknown)}"
        found.append({"verdict": NEEDS_PERSON, "evidence": evidence})
    return found


def check_steps(
    run: Callable[[str], list[StepResult]],
    commit: str,
    tip: str,
    *,
    stopped: bool = False,
    gone: Container[str] = (),
) -> Judgment | None:
    """Run a definition on the merge; when a step fails, also on its parent and on the tip.

    Args:
        run: Runs the definition on a commit; no result means that it does not apply there.
        commit: The merge.
        tip: The commit that ``main`` is at now.
        stopped: The definition ran a file on the parent that it does not run on the merge.
        gone: The names of the modules that the merge removed.

    Returns:
        The check, or None when the definition applies neither to the merge nor its parent.
    """
    results = run(commit)
    count = len(results)
    failed = [item for item in results if item.problems]
    passed: Judgment = {"verdict": PASS, "evidence": f"{count} steps passed", "steps": count}
    if results and not failed and not stopped:
        return passed
    before = {item.name: bool(item.problems) for item in run(f"{commit}^1")}
    lost = sorted(before.keys() - {item.name for item in results})
    if not failed and not lost:
        return passed if results else None
    judged: Judgment = {"verdict": NEEDS_PERSON, "evidence": ""}
    if failed:
        judged = judge(failed, before, partial(run, tip), tip, gone)
    if lost:
        names = "since the merge, this check does not run: " + ", ".join(lost)
        judged["evidence"] = f"{names}\n{judged['evidence']}".strip()
        if judged["verdict"] == BROKEN_BEFORE:
            judged["verdict"] = NEEDS_PERSON
    judged["steps"] = count
    return judged


def judge(
    failed: list[StepResult],
    before: Mapping[str, bool],
    run_tip: Callable[[], list[StepResult]],
    tip: str,
    gone: Container[str],
) -> Judgment:
    """Compare the merge with its parent and the tip.

    The merge is to blame only when the step passed on the parent, failed on the merge, and
    still fails the same way on the tip.

    Returns:
        Whether the merge is to blame for the steps that failed on it.
    """
    broke = [item for item in failed if item.name in before and not before[item.name]]
    unknown = [item for item in failed if item.name not in before]
    if not broke and not unknown:
        return {"verdict": BROKEN_BEFORE, "evidence": shown(failed)}
    latest = run_tip()
    ran = {item.name for item in latest}
    now = {item.name: signature(item) for item in latest if item.problems}
    same = [item.name for item in failed if now.get(item.name) == signature(item)]
    still = [item for item in broke if item.name in same]
    new = [item for item in unknown if item.name in same]
    found = blame(still, new, gone)
    if other := [item for item in broke + unknown if item.name in now and item.name not in same]:
        evidence = f"these steps fail with another output at {tip[:12]}\n{shown(other)}"
        found.append({"verdict": NEEDS_PERSON, "evidence": evidence})
    if missing := [item for item in broke + unknown if item.name not in ran]:
        evidence = f"these steps do not run at {tip[:12]}; a file can have moved\n{shown(missing)}"
        found.append({"verdict": NEEDS_PERSON, "evidence": evidence})
    if repaired := [item for item in broke + unknown if item.name in ran - now.keys()]:
        evidence = f"these steps do not fail at {tip[:12]}\n{shown(repaired)}"
        verdict = FIXED if any(item in broke for item in repaired) else NEEDS_PERSON
        found.append({"verdict": verdict, "evidence": evidence})
    return {
        "verdict": overall(found),
        "evidence": "\n".join(item["evidence"] for item in found),
    }


def overall(checks: Iterable[Judgment]) -> str:
    """
    Returns:
        The worst verdict: one failure fails a merge, and no check is not a pass.
    """
    found = {check["verdict"] for check in checks}
    return next((verdict for verdict in ORDER if verdict in found), UNCOVERED)


def verdict_of(judged: Iterable[Judgment], checks: Iterable[Check]) -> str:
    """
    Returns:
        The worst verdict. A pass without a check that ran a step has its own name.
    """
    verdict = overall(judged)
    ran = any(check.get("steps") for check in checks)
    return RUN_ONLY if verdict == PASS and not ran else verdict


def run_checks(
    repo: Path, merge: Merge, tip: str, known: list[Definition], errors: list[Exception]
) -> list[Check]:
    """Run the definitions that cover a merge. One that stops adds its error to the list.

    Returns:
        A check per definition that applies.
    """
    files = changed_files(repo, merge.commit)
    gone = gone_modules(repo, merge.commit)
    checks: list[Check] = []
    for definition in known:
        hit = covered(definition, files)
        if not hit:
            continue
        clock = time.monotonic()
        found = None
        with collected(errors):
            found = (
                check_scheduled(definition, repo, merge)
                if definition.kind == SCHEDULED
                else check_steps(
                    partial(run_definition, definition, repo, files=hit),
                    merge.commit,
                    tip,
                    stopped=bool(stopped_files(definition, repo, merge.commit, hit)),
                    gone=gone,
                )
            )
        if found is not None:
            checks.append(
                {
                    "id": definition.id,
                    "condition": definition.condition,
                    **found,
                    "seconds": round(time.monotonic() - clock, 1),
                }
            )
    return checks


def check_merge(repo: Path, merge: Merge, tip: str) -> Row:
    """Recheck one merge with the definitions its author could not change.

    A definition that changed since the merge runs too, the way it was before the merge. So
    a later change cannot hide a break. The old one can also be wrong. So its failure is a
    question for a person, and the run is red until then.

    When one check stops with an error, the other checks still run. A failure that they find
    stands, and its row names the error. Without a failure the merge ends in the error, which
    names the checks that finished and shows why an old one failed.

    Returns:
        The row of the merge.
    """
    started = time.monotonic()
    source = trusted_commit(repo, merge.commit, tip)
    now = git(repo, "rev-parse", "--verify", f"{tip}^{{commit}}").strip()
    known = load_definitions(repo, source)
    errors: list[Exception] = []
    checks = run_checks(repo, merge, now, known, errors)
    old: list[Definition] = []
    with collected(errors):
        old = replaced(repo, merge.commit, changed_files(repo, merge.commit), known)
    judged: list[Judgment] = list(checks)
    for check in run_checks(repo, merge, now, old, errors):
        verdict = NEEDS_PERSON if check["verdict"] == FAIL else check["verdict"]
        judged.append({"verdict": verdict, "evidence": ""})
        check["id"] = f"{check['id']} (old)"
        check["evidence"] = f"this check changed after the merge\n{check['evidence']}"
        checks.append(check)
    if overall(judged) != FAIL:
        finished = [
            f"{check['id']}: {check['verdict']}"
            + (f" ({check['evidence']})" if check["verdict"] == FAIL else "")
            for check in checks
        ]
        raise_joined(errors, f"finished {', '.join(finished)}; " if finished else "")
    row: Row = {
        "pr": merge.pr,
        "merge": merge.commit,
        "merged_at": merge.merged_at,
        "issues": list(merge.issues),
        "definitions_from": source,
        "verdict": verdict_of(judged, checks),
        "checks": checks,
        "seconds": round(time.monotonic() - started, 1),
    }
    if errors:
        row["note"] = redacted(f"stopped: {'; '.join(map(str, errors))}")
    return row
