"""GitHub wrapper: issue creation, labels, and the scrub at the output boundary."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from scripts.friction_judge.findings import scrub_home
from scripts.friction_judge.github_io import GitHub, GitHubError, LabelError


class Runner:
    """Record each script call and answer from a script-name table."""

    def __init__(self, answers: dict[str, tuple[int, dict[str, object]]]) -> None:
        self.answers = answers
        self.calls: list[list[str]] = []
        self.bodies: list[str] = []

    def __call__(self, argv: Sequence[str]) -> subprocess.CompletedProcess[str]:
        args = list(argv)
        self.calls.append(args)
        if "--body-file" in args:
            self.bodies.append(Path(args[args.index("--body-file") + 1]).read_text())
        script = next(name for name in self.answers if args[1].endswith(name))
        code, envelope = self.answers[script]
        return subprocess.CompletedProcess(args, code, json.dumps(envelope), "")


def _ok(data: dict[str, object]) -> tuple[int, dict[str, object]]:
    return 0, {"Success": True, "Data": data, "Error": None}


@pytest.fixture
def body(tmp_path: Path) -> Path:
    path = tmp_path / "body.md"
    path.write_text("read /home/someone/x.py from -home-someone-src-repo failed\n")
    return path


def _new_issue(gh: GitHub, body: Path, labels: list[str]) -> dict[str, object]:
    return gh.new_issue(
        title="read /Users/someone/x.py fails",
        body_file=body,
        labels=labels,
        blocked_by="runs under /home/someone",
        signal="8 calls",
    )


class TestNewIssue:
    def test_labels_are_applied_after_creation_by_the_script_that_creates_them(
        self, body: Path
    ) -> None:
        run = Runner(
            {
                "new_issue.py": _ok({"number": 42}),
                "set_issue_labels.py": _ok({"applied": ["friction"]}),
            }
        )
        created = _new_issue(GitHub("o", "r", run), body, ["friction"])
        assert created["number"] == 42
        create, label = run.calls
        assert "--labels" not in create
        assert label[label.index("--issue") + 1] == "42"
        assert label[label.index("--labels") + 1 :][:1] == ["friction"]

    def test_no_labels_means_no_label_call(self, body: Path) -> None:
        run = Runner({"new_issue.py": _ok({"number": 7})})
        _new_issue(GitHub("o", "r", run), body, [])
        assert len(run.calls) == 1

    def test_label_failure_names_the_issue_that_exists(self, body: Path) -> None:
        run = Runner(
            {
                "new_issue.py": _ok({"number": 42}),
                "set_issue_labels.py": (1, {"Success": False, "Error": "api down"}),
            }
        )
        with pytest.raises(LabelError) as caught:
            _new_issue(GitHub("o", "r", run), body, ["friction"])
        assert caught.value.number == 42
        assert "#42" in str(caught.value)

    def test_create_failure_is_a_plain_github_error(self, body: Path) -> None:
        run = Runner({"new_issue.py": (3, {"Success": False, "Error": "api down"})})
        with pytest.raises(GitHubError) as caught:
            _new_issue(GitHub("o", "r", run), body, ["friction"])
        assert not isinstance(caught.value, LabelError)

    def test_title_signal_and_body_leave_without_home_directories(self, body: Path) -> None:
        run = Runner({"new_issue.py": _ok({"number": 1})})
        _new_issue(GitHub("o", "r", run), body, [])
        assert "someone" not in " ".join(run.calls[0])
        assert "someone" not in run.bodies[0]

    def test_comment_body_is_scrubbed(self, body: Path) -> None:
        run = Runner({"post_issue_comment.py": _ok({})})
        GitHub("o", "r", run).comment(5, body)
        assert "someone" not in run.bodies[0]


class TestScrubHome:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("/home/someone/src", "~/src"),
            ("projects/-home-someone-src-repo/s.jsonl", "projects/~-src-repo/s.jsonl"),
            ("C:\\Users\\someone\\src", "~\\src"),
            ("/tmp/x and -homework-1", "/tmp/x and -homework-1"),
        ],
    )
    def test_home_shapes_are_replaced(self, text: str, expected: str) -> None:
        assert scrub_home(text) == expected
