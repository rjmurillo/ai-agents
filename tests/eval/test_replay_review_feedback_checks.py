"""Check the replay experiment definitions without calling historical code."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.eval import replay_review_feedback_checks as replay


def test_isolation_flags_only_direct_module_calls() -> None:
    text = (
        "import sys\n"
        "sys.path.insert(0, 'helpers')\n"
        "def setup(monkeypatch):\n"
        "    monkeypatch.syspath_prepend('helpers')\n"
        "if condition:\n"
        "    sys.path.append('helpers')\n"
    )
    assert replay.isolation_lines(text) == [2]


@pytest.mark.parametrize("handler", ["UnicodeDecodeError", "ValueError", "Exception", ""])
def test_read_handler_has_decode_boundary(handler: str) -> None:
    text = f"try:\n    path.read_text()\nexcept OSError:\n    pass\nexcept {handler}:\n    pass\n"
    assert replay.read_handler_spans(text) == []


def test_read_handler_reports_read_and_handler() -> None:
    text = "try:\n    path.read_text()\nexcept OSError:\n    pass\n"
    assert replay.read_handler_spans(text) == [(2, 2), (3, 3)]


def test_read_handler_excludes_non_read_calls() -> None:
    text = "try:\n    path.exists()\nexcept OSError:\n    pass\n"
    assert replay.read_handler_spans(text) == []


def test_line_window() -> None:
    assert replay.near(7, [(10, 12)])
    assert replay.near(15, [(10, 12)])
    assert not replay.near(6, [(10, 12)])
    assert not replay.near(16, [(10, 12)])


@pytest.mark.parametrize("sha,path", [("HEAD", "test.py"), ("a" * 40, "../test.py")])
def test_source_rejects_unpinned_or_outside_path(sha: str, path: str) -> None:
    with pytest.raises(ValueError, match="full commit SHA"):
        replay.source(sha, path)


def test_replay_counts_hits_misses_and_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def source(_sha: str, path: str) -> str:
        if path == "missing.py":
            raise subprocess.CalledProcessError(128, ["git", "show"])
        if path == "hit.py":
            return "import sys\nsys.path.insert(0, 'helpers')\n"
        return "import sys\n"

    monkeypatch.setattr(replay, "source", source)
    rows = [
        {"pattern": "sys-path-leak", "split": "derive", "commit": "a" * 40, "path": path, "line": 2}
        for path in ("hit.py", "miss.py", "missing.py")
    ]
    rows.append({"pattern": "exit-code-doc-drift", "split": "heldout"})
    assert replay.replay(rows) == {
        "sys-path-leak.derive": {
            "baseline_hits": 0,
            "candidate_hits": 1,
            "rows": 3,
            "unavailable": 1,
        }
    }


@pytest.mark.parametrize(
    ("changed_script", "documented_code", "hunk", "expected"),
    [
        (True, 0, "@@ -0,0 +1,7 @@", (True, True)),
        (False, 0, "@@ -7 +7 @@", (False, True)),
        (True, 0, "@@ -8 +7,0 @@", (True, True)),
        (False, 2, "@@ -7 +7 @@", (False, False)),
    ],
)
def test_exit_code_replay_positive_and_negative_controls(
    monkeypatch: pytest.MonkeyPatch,
    changed_script: bool,
    documented_code: int,
    hunk: str,
    expected: tuple[bool, bool],
) -> None:
    doc = (
        "Run `tools/cli.py`.\n\n## Exit Codes\n\n| Code | Meaning |\n"
        f"| --- | --- |\n| {documented_code} | result |\n"
    )

    def git(*args: str) -> str:
        if "--unified=0" in args:
            return hunk + "\n"
        assert "--name-only" in args
        return "tools/cli.py\n" if changed_script else ""

    def source(_sha: str, path: str) -> str:
        assert path == "tools/cli.py"
        return "def main():\n    return 2\n"

    monkeypatch.setattr(replay, "git", git)
    monkeypatch.setattr(replay, "source", source)
    row = {"path": "README.md", "commit": "a" * 40, "merge_base": "b" * 40, "line": 7}
    assert replay.exit_code_hits(row, doc) == expected


def test_baseline_digest_refuses_changed_checker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "checker.py"
    path.write_bytes(b"original")
    monkeypatch.setattr(replay, "ROOT", tmp_path)
    monkeypatch.setattr(
        replay, "BASELINE_DIGESTS", {"checker.py": hashlib.sha256(b"original").hexdigest()}
    )
    replay.check_baseline()
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="baseline checker changed"):
        replay.check_baseline()


def test_main_distinguishes_config_and_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "cases.jsonl"
    monkeypatch.setattr(replay, "check_baseline", lambda: None)
    monkeypatch.setattr(sys, "argv", ["replay", "--cases", str(path)])
    assert replay.main() == 2
    assert "error:" in capsys.readouterr().err
    path.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(replay, "replay", lambda rows: {"test": {"rows": 1, "unavailable": 1}})
    assert replay.main() == 1
    assert json.loads(capsys.readouterr().out) == {"test": {"rows": 1, "unavailable": 1}}


def test_exit_code_replay_marks_invalid_python_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {
        "path": "cli.py",
        "commit": "a" * 40,
        "merge_base": "b" * 40,
        "line": 2,
        "pattern": "exit-code-doc-drift",
        "split": "derive",
    }
    monkeypatch.setattr(
        replay, "git", lambda *args: "@@ -0,0 +1,2 @@\n" if "--unified=0" in args else "cli.py\n"
    )
    monkeypatch.setattr(replay, "source", lambda *_args: "def main(:\n    return 2\n")
    assert replay.replay([row]) == {"exit-code-doc-drift.derive": {"rows": 1, "unavailable": 1}}
