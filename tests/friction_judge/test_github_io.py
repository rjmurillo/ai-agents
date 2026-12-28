"""GitHub wrapper: issue creation, labels, and the scrub at the output boundary."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

from scripts.friction_judge import __main__ as cli
from scripts.friction_judge import cycle
from scripts.friction_judge.findings import scrub_home
from scripts.friction_judge.github_io import GitHub, GitHubError, LabelError, identity_marker
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.friction_judge.github_io import Runner
    from scripts.friction_judge.schema import Envelope, ScriptData


class Completed(NamedTuple):
    """The three fields of a finished process that the GitHub wrapper reads."""

    returncode: int
    stdout: str
    stderr: str = ""


class RecordingRunner:
    """Record each script call and answer from a script-name table."""

    def __init__(self, answers: dict[str, tuple[int, Envelope]]) -> None:
        self.answers = answers
        self.calls: list[list[str]] = []
        self.bodies: list[str] = []

    def __call__(self, argv: Sequence[str]) -> Completed:
        args = list(argv)
        self.calls.append(args)
        if "--body-file" in args:
            self.bodies.append(
                Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
            )
        script = next(name for name in self.answers if args[1].endswith(name))
        code, envelope = self.answers[script]
        return Completed(code, json.dumps(envelope))


class _EmptyQueue:
    """Answer every read with an empty list, so the queue command runs with no GitHub."""

    def __call__(self, _argv: Sequence[str]) -> Completed:
        data = {"issues": [], "count": 0, "truncated": False, "comments": []}
        return Completed(0, json.dumps({"Success": True, "Data": data, "Error": None}))


def _github(run: RecordingRunner) -> GitHub:
    return GitHub("o", "r", cast("Runner", run))


def _ok(data: ScriptData) -> tuple[int, Envelope]:
    return 0, {"Success": True, "Data": data, "Error": None}


@pytest.fixture
def body(tmp_path: Path) -> Path:
    path = tmp_path / "body.md"
    path.write_text(
        "read /home/someone/x.py from -home-someone-src-repo failed\n", encoding="utf-8"
    )
    return path


def _new_issue(gh: GitHub, body: Path, labels: list[str]) -> ScriptData:
    return gh.new_issue(
        title="read /Users/someone/x.py fails",
        body_file=body,
        labels=labels,
        blocked_by="runs under /home/someone",
        signal="8 calls",
    )


def test_labels_are_applied_after_creation_by_the_script_that_creates_them(body: Path) -> None:
    run = RecordingRunner(
        {
            "new_issue.py": _ok({"number": 42}),
            "set_issue_labels.py": _ok({}),
        }
    )
    created = _new_issue(_github(run), body, ["friction"])
    expect_equal(created["number"], 42)
    create, label = run.calls
    expect("--labels" not in create, "the create call carried --labels")
    expect_equal(label[label.index("--issue") + 1], "42")
    expect_equal(label[label.index("--labels") + 1 :][:1], ["friction"])


def _label_batches(run: RecordingRunner) -> list[list[str]]:
    calls = [call for call in run.calls if "--labels" in call]
    known = {"friction", "friction:unmeasured"}
    return [[arg for arg in call if arg in known] for call in calls]


def test_the_queue_label_goes_last_in_its_own_call(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": _ok({"number": 42}), "set_issue_labels.py": _ok({})})
    _new_issue(_github(run), body, ["friction", "friction:unmeasured"])
    expect_equal(_label_batches(run), [["friction:unmeasured"], ["friction"]])


def test_a_failed_state_label_keeps_the_issue_out_of_the_queue(body: Path) -> None:
    failed: tuple[int, Envelope] = (3, {"Success": False, "Error": "api down"})
    run = RecordingRunner({"new_issue.py": _ok({"number": 42}), "set_issue_labels.py": failed})
    with pytest.raises(LabelError):
        _new_issue(_github(run), body, ["friction", "friction:unmeasured"])
    expect_equal(_label_batches(run), [["friction:unmeasured"]])


def test_the_client_milestone_goes_to_the_create_call(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": _ok({"number": 7})})
    _new_issue(GitHub("o", "r", cast("Runner", run), milestone="-roadmap"), body, [])
    [create] = run.calls
    expect("--milestone=-roadmap" in create, f"milestone arguments: {create}")


def test_a_client_without_a_milestone_sends_no_milestone_flag(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": _ok({"number": 7})})
    _new_issue(_github(run), body, [])
    expect(not any(arg.startswith("--milestone") for arg in run.calls[0]), "unexpected milestone")


def test_a_bad_milestone_creates_no_issue_and_no_label_call(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": (2, {"Success": False, "Error": "no milestone Nope"})})
    with pytest.raises(GitHubError):
        _new_issue(GitHub("o", "r", cast("Runner", run), milestone="Nope"), body, ["friction"])
    expect_equal(len(run.calls), 1)


def test_the_cli_builds_its_client_with_the_configured_default_milestone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[str | None] = []

    def factory(owner: str, repo: str, milestone: str | None = None) -> GitHub:
        built.append(milestone)
        return GitHub(owner, repo, cast("Runner", _EmptyQueue()))

    monkeypatch.setattr(cli, "GitHub", factory)
    expect_equal(cli.main(["queue"]), 0)
    expect_equal(built, ["Future"])


def test_no_labels_means_no_label_call(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": _ok({"number": 7})})
    _new_issue(_github(run), body, [])
    expect_equal(len(run.calls), 1)


def test_label_failure_names_the_issue_that_exists(body: Path) -> None:
    run = RecordingRunner(
        {
            "new_issue.py": _ok({"number": 42}),
            "set_issue_labels.py": (1, {"Success": False, "Error": "api down"}),
        }
    )
    with pytest.raises(LabelError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect_equal(caught.value.number, 42)
    expect("#42" in str(caught.value), "the error does not name issue #42")


def test_create_failure_is_a_plain_github_error(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": (3, {"Success": False, "Error": "api down"})})
    with pytest.raises(GitHubError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect(not isinstance(caught.value, LabelError), "a create failure raised LabelError")


MARKER = "<!-- friction-key: actions:red:ci -->"
TIMED_OUT: Envelope = cast(
    "Envelope",
    {"Success": False, "Error": "timed out", "Data": {"existing_issue": {"number": 77}}},
)


@pytest.mark.parametrize(
    ("candidate_body", "reused"),
    [(f"{MARKER}\nbody", True), ("<!-- friction-key: actions:red:other -->", False)],
)
def test_a_timeout_candidate_is_reused_only_when_it_carries_the_marker(
    tmp_path: Path, candidate_body: str, *, reused: bool
) -> None:
    body = tmp_path / "body.md"
    body.write_text(f"{MARKER}\nci fails\n", encoding="utf-8")
    run = RecordingRunner(
        {
            "new_issue.py": (3, TIMED_OUT),
            "get_issue_context.py": _ok({"body": candidate_body}),
        }
    )
    with pytest.raises(GitHubError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect_equal(isinstance(caught.value, LabelError), reused)
    expect_equal(len(run.calls), 2)


def test_a_timeout_candidate_is_not_reused_for_a_body_without_a_marker(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": (3, TIMED_OUT), "get_issue_context.py": _ok({})})
    with pytest.raises(GitHubError, match="not reused") as caught:
        _new_issue(_github(run), body, ["friction"])
    expect(not isinstance(caught.value, LabelError), "an unmarked candidate was reused")


def test_a_post_create_failure_keeps_the_created_issue_number(body: Path) -> None:
    failed: Envelope = cast(
        "Envelope",
        {
            "Success": False,
            "Error": "created but label application failed",
            "Data": {"issue_number": 91, "url": "https://github.com/o/r/issues/91"},
        },
    )
    run = RecordingRunner({"new_issue.py": (3, failed)})
    with pytest.raises(LabelError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect_equal(caught.value.number, 91)
    expect_equal(len(run.calls), 1)


@pytest.mark.parametrize("number", ["abc", True, None, 0.5, -3])
def test_a_non_integer_issue_number_is_not_recovered(body: Path, number: object) -> None:
    failed: Envelope = cast(
        "Envelope", {"Success": False, "Error": "boom", "Data": {"issue_number": number}}
    )
    run = RecordingRunner({"new_issue.py": (3, failed)})
    with pytest.raises(GitHubError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect(not isinstance(caught.value, LabelError), "a malformed number was recovered")


def test_title_signal_and_body_leave_without_home_directories(body: Path) -> None:
    run = RecordingRunner({"new_issue.py": _ok({"number": 1})})
    _new_issue(_github(run), body, [])
    expect("someone" not in " ".join(run.calls[0]), "a home directory reached the call")
    expect("someone" not in run.bodies[0], "a home directory reached the body")


def test_comment_body_is_scrubbed(body: Path) -> None:
    run = RecordingRunner({"post_issue_comment.py": _ok({})})
    _github(run).comment(5, body)
    expect("someone" not in run.bodies[0], "a home directory reached the comment body")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("/home/someone/src", "~/src"),
        ("projects/-home-someone-src-repo/s.jsonl", "projects/~/s.jsonl"),
        ("projects/-home-jane-doe-src-repo/s.jsonl", "projects/~/s.jsonl"),
        ("projects/C--Users-jane-doe-src/s.jsonl", "projects/C-~/s.jsonl"),
        ("C:\\Users\\someone\\src", "~\\src"),
        ("C:\\Users\\Jane Doe\\src\\x.py", "~\\src\\x.py"),
        ("/srv/x and -homework-1", "/srv/x and -homework-1"),
    ],
)
def test_home_shapes_are_replaced(text: str, expected: str) -> None:
    expect_equal(scrub_home(text), expected)


def test_the_ledger_body_carries_an_identity_marker() -> None:
    expect_equal(identity_marker(cycle.LEDGER_BODY), cycle.LEDGER_MARKER)


def test_an_unreadable_candidate_keeps_its_number_for_a_checked_retry(tmp_path: Path) -> None:
    body = tmp_path / "body.md"
    body.write_text(f"{MARKER}\nci fails\n", encoding="utf-8")
    run = RecordingRunner(
        {
            "new_issue.py": (3, TIMED_OUT),
            "get_issue_context.py": (3, {"Success": False, "Error": "api down"}),
        }
    )
    with pytest.raises(LabelError) as caught:
        _new_issue(_github(run), body, ["friction"])
    expect_equal(caught.value.number, 77)


@pytest.mark.parametrize(("candidate_body", "labeled"), [(MARKER, True), ("other", False)])
def test_label_owned_labels_only_an_issue_with_the_marker(
    candidate_body: str, *, labeled: bool
) -> None:
    run = RecordingRunner(
        {"get_issue_context.py": _ok({"body": candidate_body}), "set_issue_labels.py": _ok({})}
    )
    gh = _github(run)
    if labeled:
        gh.label_owned(77, MARKER, ["friction"])
    else:
        with pytest.raises(GitHubError, match="not labeled"):
            gh.label_owned(77, MARKER, ["friction"])
    scripts = [Path(call[1]).name for call in run.calls]
    expect_equal("set_issue_labels.py" in scripts, labeled)
