"""Check the replay experiment definitions without calling historical code."""

import subprocess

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
