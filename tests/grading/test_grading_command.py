"""The command line, the CI event, and the rulings that clear an edited test."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.grading import __main__ as cli
from scripts.grading import rulings, run
from scripts.grading.tree import Pair, merge_from_ci
from scripts.recheck.tools import OutsideError
from tests.grading.conftest import (
    GATE,
    GATE_FILE,
    GATE_TEST,
    NEVER,
    TEST_FILE,
    graded,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.recheck.rows import Json
    from tests.recheck.small_repo import Repo


def comment(number: int, mark: str, data: dict[str, Json]) -> dict[str, Json]:
    return {
        "id": number,
        "body": f"{mark}\n```json\n{json.dumps(data)}\n```",
        "author_association": "OWNER",
        "created_at": "2026-12-29T00:00:00Z",
        "updated_at": "2026-12-29T00:00:00Z",
    }


def test_only_a_ruling_on_the_same_edit_lets_a_changed_test_pass(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    posted: list[dict[str, Json]] = []
    monkeypatch.setattr(rulings, "gh", lambda *_: "\n".join(map(json.dumps, posted)))
    other = GATE.replace("bool(changed)", "len(changed) > 1")
    fitted = GATE_TEST.replace('["a"]) is True', '["a", "b"]) is True').replace("[name]", "[1, 2]")
    repo.commit({GATE_FILE: other, TEST_FILE: fitted})

    first = graded(repo, pull_request=7)
    expect_equal(first["verdict"], "fail")

    posted += [
        comment(1, rulings.DISPUTE, {"worker": "a", "files": {**first["digests"]}}),
        comment(2, rulings.RULING, {"dispute": "1", "verdict": "accept", "reviewer": "critic"}),
    ]
    accepted = graded(repo, pull_request=7)
    expect_equal((accepted["verdict"], accepted["digests"]), ("pass", {}))
    expect_equal(set(accepted["accepted"]), {TEST_FILE})

    repo.commit({TEST_FILE: f"{fitted}\n# One more edit after the ruling.\n"})
    expect_equal(graded(repo, pull_request=7)["verdict"], "fail")


def test_the_command_names_the_files_and_the_next_step(
    repo: Repo, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER, TEST_FILE: f"{GATE_TEST}\n"})
    path = tmp_path / "record.json"

    expect_equal(cli.main(["--base", "main", "--record", str(path)]), 1)

    record = json.loads(path.read_text(encoding="utf-8"))
    shown = capsys.readouterr().out
    expect_equal(record["restored"], [TEST_FILE])
    # The log redactor must not hide the digest that the worker has to quote.
    expect(
        rulings.dispute_text(record["digests"]) in shown, "the text of the dispute must be shown"
    )
    expect(
        f"--base {record['base']} --head {record['head']}" in shown,
        "the command to repeat the grade must be shown",
    )


@pytest.mark.parametrize("number", [None, 7])
def test_the_retry_reads_the_ruling(repo: Repo, number: int | None) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    record["pull_request"] = number

    shown = cli.explain(record)

    expect_equal("again with `--pull-request <number>`" in shown, number is None)
    expect_equal(shown.endswith(" --pull-request 7"), number is not None)


def test_no_dispute_is_offered_after_the_last_one(repo: Repo) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    record["disputes_used"] = rulings.MAX_DISPUTES

    shown = cli.explain(record)

    expect("Stop, and abandon the work" in shown, "the way out must be named")
    expect(rulings.DISPUTE not in shown, "no third dispute may be offered")


def test_a_conflict_with_the_base_is_bad_input(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER})
    repo.git("checkout", "-q", "main")
    repo.commit({GATE_FILE: "def should_run(changed):\n    return True\n"})
    repo.git("checkout", "-q", "work")

    expect_equal(cli.main(["--base", "main"]), 2)
    expect("merge the base first" in capsys.readouterr().err, "the error must name the next step")


@pytest.mark.usefixtures("repo")
def test_an_unknown_commit_does_not_pass() -> None:
    expect_equal(cli.main(["--base", "no-such-branch"]), 3)


def test_ci_grades_the_merge_that_github_made(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    head = repo.commit({GATE_FILE: NEVER, TEST_FILE: GATE_TEST.replace("is True", "is False")})
    base = repo.git("rev-parse", "main")
    repo.git("checkout", "-q", "--detach", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "m", "work")
    merge = repo.git("rev-parse", "HEAD")
    repo.git("remote", "add", "origin", str(repo.path))
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"number": 7}), encoding="utf-8")
    monkeypatch.setattr(rulings, "gh", lambda *_: "")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    # A test run for a push to main has this value.
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_SHA", merge)
    path = tmp_path / "record.json"

    expect_equal(cli.main(["--ci", "--record", str(path)]), 1)

    record = json.loads(path.read_text(encoding="utf-8"))
    expect_equal((record["base"], record["head"], record["merge"]), (base, head, merge))
    expect_equal(record["pull_request"], 7)

    monkeypatch.setenv("GITHUB_SHA", base)
    expect_equal(cli.main(["--ci"]), 2)


def test_ci_finds_the_parents_in_a_checkout_of_one_commit(repo: Repo, tmp_path: Path) -> None:
    head = repo.commit({GATE_FILE: NEVER})
    base = repo.git("rev-parse", "main")
    repo.git("checkout", "-q", "--detach", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "m", "work")
    merge = repo.git("rev-parse", "HEAD")
    shallow = tmp_path / "shallow"
    repo.git("clone", "-q", "--depth", "1", repo.path.as_uri(), str(shallow))

    expect_equal(merge_from_ci(shallow, merge), Pair(base, head, merge))


@pytest.mark.parametrize(("ref", "code"), [("refs/heads/work", 2), ("refs/heads/main", 0)])
def test_a_start_by_hand_on_a_branch_does_not_pass(
    ref: str, code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", ref)

    expect_equal(cli.main(["--ci"]), code)


@pytest.mark.parametrize("event", ["push", "merge_group"])
def test_ci_has_nothing_to_grade_without_a_pull_request(
    event: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/work")

    expect_equal(cli.main(["--ci"]), 0)


def test_an_error_cannot_give_the_runner_an_order(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fails(*_: str | Path) -> None:
        message = "npm said\n::add-mask::a"
        raise OutsideError(message)

    monkeypatch.setattr(cli, "merge_of", fails)

    expect_equal(cli.main([]), 3)
    shown = capsys.readouterr().err
    expect("npm said" in shown, shown)
    expect("\n::" not in shown, shown)


def test_the_summary_names_a_run_that_did_not_finish(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})
    monkeypatch.setattr(run, "RUN_SECONDS", 0)

    expect_equal(cli.main(["--base", "main"]), 1)
    expect("The base run did not finish after 0 s" in capsys.readouterr().out, "no reason")
