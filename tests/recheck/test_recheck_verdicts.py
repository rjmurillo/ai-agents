"""What a merge gets when its checks disagree, or when a check changed after it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.ci import post_merge_recheck as command
from scripts.recheck import check, definitions
from scripts.recheck.steps import StepResult
from scripts.recheck.tools import RecheckError, git
from tests.lib.expectations import expect, expect_equal
from tests.recheck.small_repo import COUNTER, LOSSY, RESTART, judged, suite

if TYPE_CHECKING:
    from scripts.recheck.rows import Check, RawDefinition
    from tests.recheck.small_repo import Repo

REPO = Path(__file__).resolve().parents[2]
#: The restart check without the step that shows a lost count.
SOFT: RawDefinition = RESTART | {"steps": RESTART["steps"][:1]}


def test_a_break_does_not_hide_the_other_failures() -> None:
    names = {"a": "SyntaxError", "b": "No module named 'x'", "c": "exit 1"}
    first, second, third = (StepResult(name, (text,), 0.0) for name, text in names.items())
    found = check.judge(
        [first, second, third],
        {"a": False, "b": False},
        lambda: [first, second, third],
        "0" * 40,
        (),
    )
    expect_equal(found["verdict"], "fail")
    expect(all(text in found["evidence"] for text in names.values()), repr(found["evidence"]))


@pytest.mark.parametrize(
    ("merge", "tip", "same"),
    [
        ("RuntimeError: HTTP 401", "RuntimeError: HTTP 500", False),
        ("RuntimeError: HTTP 401", "RuntimeError: HTTP 401", True),
        ("RuntimeError: process 41234 died", "RuntimeError: process 52345 died", True),
    ],
)
def test_another_http_status_is_another_failure(merge: str, tip: str, *, same: bool) -> None:
    first, second = (
        check.signature(StepResult("a", ("exit 1", text), 0.0)) for text in (merge, tip)
    )
    expect_equal(first == second, same)


def test_each_path_of_a_definition_is_in_git() -> None:
    rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
    listed = git(REPO, "ls-files").splitlines()
    needed = {path for item in rows["definitions"] for path in item.get("needs_files", ())}
    expect_equal(sorted(needed - set(listed)), [])
    patterns = {pattern for item in rows["definitions"] for pattern in item["touches"]}
    expect(bool(patterns), "no pattern was read")
    dead = [
        pattern
        for pattern in sorted(patterns)
        if not any(map(definitions.pattern_of(pattern).match, listed))
    ]
    expect_equal(dead, [])


def test_a_check_covers_the_files_that_it_loads_and_no_other() -> None:
    rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))["definitions"]
    known = {row["id"]: definitions.read_definition(row) for row in rows}
    unused = ".claude/lib/qa_report.py"
    expect((REPO / unused).is_file(), f"{unused} is gone: name another file that no hook loads")
    expect_equal(definitions.covered(known["hook-dispatch-restart"], [unused]), [])
    loaded = "src/claude/lib/failure_classifier/classifier.py"
    expect_equal(definitions.covered(known["nudge-hook-restart"], [loaded]), [loaded])
    forge = next(row for row in rows if row["id"] == "forge-command")
    profiles = [name for name in forge["needs_files"] if name.startswith(".project-toolkit/")]
    expect(bool(profiles), "the output that the Forge check expects needs a stored profile")
    expect_equal(definitions.covered(known["forge-command"], profiles), profiles)


def test_a_merge_that_removes_a_needed_file_goes_to_a_person(repo: Repo) -> None:
    changes: RawDefinition = {"touches": ["app/**"], "needs_files": ["app/data.json"]}
    repo.commit(suite(RESTART | changes) | {"app/job.py": COUNTER, "app/data.json": "1"})
    (repo.path / "app/data.json").unlink()
    row = judged(repo, repo.commit({}))
    expect_equal(row["verdict"], "needs-person")
    expect("does not run: restart, start" in row["checks"][0]["evidence"], repr(row["checks"]))


@pytest.mark.parametrize(
    ("verdicts", "steps", "expected"),
    [
        (["pass"], [0], check.RUN_ONLY),
        (["pass", "pass"], [0, 2], "pass"),
        (["needs-person"], [0], "needs-person"),
        ([], [], "uncovered"),
    ],
)
def test_only_a_check_that_ran_a_step_gives_a_pass(
    verdicts: list[str], steps: list[int], expected: str
) -> None:
    checks: list[Check] = [
        {
            "id": "a",
            "condition": "c",
            "verdict": verdict,
            "evidence": "",
            "seconds": 0.0,
            "steps": count,
        }
        for verdict, count in zip(verdicts, steps, strict=True)
    ]
    expect_equal(check.named(check.overall(checks), checks), expected)


@pytest.mark.parametrize(
    ("kind", "names", "usable"),
    [
        ("steps", ["start", "restart"], True),
        ("steps", ["start", "start"], False),
        ("each-file", ["{file} (start)", "{file} (restart)"], True),
        ("each-file", ["{file} (start)", "restart"], False),
    ],
)
def test_each_step_result_needs_its_own_name(kind: str, names: list[str], *, usable: bool) -> None:
    step = RESTART["steps"][0]
    raw: RawDefinition = RESTART | {
        "kind": kind,
        "steps": [step | {"name": name} for name in names],
    }
    if usable:
        expect_equal(len(definitions.read_definition(raw).steps), len(names))
    else:
        with pytest.raises(RecheckError, match="is not usable"):
            definitions.read_definition(raw)


class TestOldCheck:
    @staticmethod
    @pytest.mark.parametrize(
        ("code", "verdicts", "verdict", "exit_code"),
        [
            (LOSSY, ["pass", "fail"], "needs-person", command.EXIT_FAILED),
            (COUNTER + "#\n", ["pass", "pass"], "pass", command.EXIT_OK),
        ],
    )
    def test_a_check_that_a_later_merge_softened_still_runs(
        repo: Repo, code: str, verdicts: list[str], verdict: str, exit_code: int
    ) -> None:
        merge = repo.commit({"app/job.py": code})
        repo.commit(suite(SOFT))
        row = judged(repo, merge)
        expect_equal([item["verdict"] for item in row["checks"]], verdicts)
        expect_equal([item["id"] for item in row["checks"]], ["restart", "restart (old)"])
        expect("changed after the merge" in row["checks"][1]["evidence"], repr(row["checks"]))
        expect_equal((row["verdict"], command.code_of(row)), (verdict, exit_code))

    @staticmethod
    def test_an_error_of_another_check_keeps_the_reason(repo: Repo) -> None:
        broken: RawDefinition = RESTART | {
            "id": "broken",
            "steps": [{"name": "x", "run": ["no-such-program-8520"]}],
        }
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(SOFT, broken))
        with pytest.raises(
            RecheckError,
            match=r"(?s)^the step.*no-such-program-8520'; finished restart: pass, "
            r"restart \(old\): fail \(this check changed.*lacks 'again'",
        ):
            judged(repo, merge)

    @staticmethod
    def test_a_check_that_is_gone_still_runs(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(RESTART | {"touches": ["other/*.py"]}))
        row = judged(repo, merge)
        expect_equal([item["id"] for item in row["checks"]], ["restart (old)"])
        expect_equal((row["verdict"], command.code_of(row)), ("needs-person", command.EXIT_FAILED))

    @staticmethod
    def test_a_corrected_check_counts_beside_the_old_one(repo: Repo) -> None:
        repo.commit(suite(SOFT))
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(RESTART))
        row = judged(repo, merge)
        expect_equal([item["verdict"] for item in row["checks"]], ["fail", "pass"])
        expect_equal(row["verdict"], "fail")
