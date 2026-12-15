"""Tests for the freeze manifest.

Each test builds a small repository tree under `tmp_path`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals.workflow_value import wv_freeze
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

PACKAGE = Path("evals") / "workflow_value"


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    for rel, body in {
        "wv_score.py": "X = 1\n",
        "wv_report.py": "R = 1\n",
        "tasks.json": "{}\n",
        "splits.json": "{}\n",
        "forge/gh.py": "G = 1\n",
        "fixtures/one/fixture.json": "{}\n",
        "README.md": "text\n",
    }.items():
        path = repo / PACKAGE / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "bash_runner.py").write_text("B = 1\n", encoding="utf-8")
    protocol = {"status": "draft", "arm_commit": "a" * 40, "reps": 10}
    (repo / PACKAGE / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    return repo


def _protocol(repo: Path) -> Path:
    return repo / PACKAGE / "protocol.json"


def _cfg(repo: Path) -> dict[str, str]:
    return dict(json.loads(_protocol(repo).read_text(encoding="utf-8")))


def test_manifest_holds_the_frozen_files_and_leaves_out_the_report_and_the_docs(
    tmp_path: Path,
) -> None:
    files = wv_freeze.manifest(_repo(tmp_path))
    expected = [
        "evals/workflow_value/fixtures/one/fixture.json",
        "evals/workflow_value/forge/gh.py",
        "evals/workflow_value/splits.json",
        "evals/workflow_value/tasks.json",
        "evals/workflow_value/wv_score.py",
    ]
    verify_equal(list(files), expected)


def test_file_hash_reads_crlf_as_lf(tmp_path: Path) -> None:
    (tmp_path / "lf").write_bytes(b"a\nb\n")
    (tmp_path / "crlf").write_bytes(b"a\r\nb\r\n")
    (tmp_path / "other").write_bytes(b"a\nc\n")
    verify_equal(wv_freeze.sha256_file(tmp_path / "crlf"), wv_freeze.sha256_file(tmp_path / "lf"))
    verify(wv_freeze.sha256_file(tmp_path / "other") != wv_freeze.sha256_file(tmp_path / "lf"))


def test_digest_does_not_depend_on_the_key_order() -> None:
    verify_equal(wv_freeze.digest({"a": "1", "b": "2"}), wv_freeze.digest({"b": "2", "a": "1"}))
    verify(wv_freeze.digest({"a": "1"}) != wv_freeze.digest({"a": "2"}))


def test_a_draft_protocol_gives_no_problem(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_a_frozen_protocol_with_no_manifest_is_a_problem(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    verify_equal(
        wv_freeze.problems({"status": "frozen"}, repo),
        ["the protocol is frozen and holds no manifest"],
    )


def test_write_freezes_and_the_tree_then_has_no_problem(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    cfg = wv_freeze.write(_protocol(repo), repo)
    verify_equal(cfg["status"], "frozen")
    verify_equal(cfg["frozen"]["digest"], wv_freeze.digest(wv_freeze.manifest(repo)))
    verify_equal(_cfg(repo), cfg)
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


@pytest.mark.parametrize(
    ("rel", "body", "expected"),
    [
        ("wv_score.py", "X = 2\n", "evals/workflow_value/wv_score.py: changed after the freeze"),
        ("tasks.json", '{"a": 1}\n', "evals/workflow_value/tasks.json: changed after the freeze"),
        ("wv_new.py", "N = 1\n", "evals/workflow_value/wv_new.py: not registered"),
        ("wv_report.py", "R = 2\n", None),
        ("README.md", "new text\n", None),
    ],
)
def test_problems_names_each_frozen_file_that_differs(
    tmp_path: Path, rel: str, body: str, expected: str | None
) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / PACKAGE / rel).write_text(body, encoding="utf-8")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [expected] if expected else [])


def test_problems_names_a_registered_file_that_is_gone(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / PACKAGE / "splits.json").rename(repo / PACKAGE / "splits.txt")
    verify_equal(
        wv_freeze.problems(_cfg(repo), repo),
        ["evals/workflow_value/splits.json: registered and missing"],
    )


def test_problems_names_a_protocol_field_that_changed_after_the_freeze(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    cfg = wv_freeze.write(_protocol(repo), repo)
    verify_equal(
        wv_freeze.problems({**cfg, "reps": 3}, repo),
        ["protocol.json: a field changed after the freeze"],
    )
    verify_equal(wv_freeze.problems({**cfg, "reps": 10}, repo), [])


def test_stamp_binds_a_run_folder_and_logs_each_start(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "runs"
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])
    first = (out / wv_freeze.EXPERIMENT).read_text(encoding="utf-8")
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])
    verify_equal((out / wv_freeze.EXPERIMENT).read_text(encoding="utf-8"), first)
    lines = (out / wv_freeze.INVOCATIONS).read_text(encoding="utf-8").splitlines()
    verify_equal(len(lines), 2)
    verify_equal(json.loads(lines[0])["arm_commit"], "a" * 40)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ("protocol", "protocol_sha256"),
        ("code", "manifest_digest"),
        ("runner", "runner_sha256"),
    ],
)
def test_stamp_refuses_a_run_folder_of_another_protocol_or_code(
    tmp_path: Path, change: str, field: str
) -> None:
    repo = _repo(tmp_path)
    out = tmp_path / "runs"
    wv_freeze.stamp(out, _protocol(repo), repo)
    changed = {
        "protocol": (_protocol(repo), json.dumps({**_cfg(repo), "reps": 3})),
        "code": (repo / PACKAGE / "wv_score.py", "X = 3\n"),
        "runner": (repo / "tests" / "bash_runner.py", "B = 2\n"),
    }
    path, text = changed[change]
    path.write_text(text, encoding="utf-8")
    found = wv_freeze.stamp(out, _protocol(repo), repo)
    verify_equal(len(found), 1)
    verify(found[0].startswith(f"{field}: the run folder holds attempts of another value"))
    verify_equal(len((out / wv_freeze.INVOCATIONS).read_text(encoding="utf-8").splitlines()), 1)


def test_a_change_to_the_shared_runner_is_no_freeze_problem(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / "tests" / "bash_runner.py").write_text("B = 2\n", encoding="utf-8")
    verify_equal(wv_freeze.problems(_cfg(repo), repo), [])


def test_stamp_refuses_a_runner_that_changed_after_the_freeze(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    out = tmp_path / "runs"
    (repo / "tests" / "bash_runner.py").write_text("B = 2\n", encoding="utf-8")
    verify_equal(
        wv_freeze.stamp(out, _protocol(repo), repo),
        ["tests/bash_runner.py: differs from the hash stored at the freeze"],
    )
    verify(not out.exists())
    (repo / "tests" / "bash_runner.py").write_text("B = 1\n", encoding="utf-8")
    verify_equal(wv_freeze.stamp(out, _protocol(repo), repo), [])


def test_stamp_refuses_a_frozen_protocol_with_no_stored_runner_hash(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    cfg = json.loads(_protocol(repo).read_text(encoding="utf-8"))
    cfg["frozen"].pop("runner_sha256")
    _protocol(repo).write_text(json.dumps(cfg), encoding="utf-8")
    out = tmp_path / "runs"
    verify_equal(
        wv_freeze.stamp(out, _protocol(repo), repo),
        ["tests/bash_runner.py: differs from the hash stored at the freeze"],
    )
    verify(not out.exists())


def test_stamp_refuses_a_frozen_tree_that_changed_and_writes_nothing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    wv_freeze.write(_protocol(repo), repo)
    (repo / PACKAGE / "wv_score.py").write_text("X = 4\n", encoding="utf-8")
    out = tmp_path / "runs"
    found = wv_freeze.stamp(out, _protocol(repo), repo)
    verify_equal(found, ["evals/workflow_value/wv_score.py: changed after the freeze"])
    verify(not out.exists())


def test_main_show_check_and_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    monkeypatch.setattr(wv_freeze, "REPO", repo)
    protocol = ["--protocol", str(_protocol(repo))]
    verify_equal(wv_freeze.main(["show", *protocol]), 0)
    verify_equal(len(json.loads(capsys.readouterr().out)["files"]), 5)
    verify_equal(wv_freeze.main(["write", *protocol]), 0)
    verify(capsys.readouterr().out.startswith("frozen: 5 files, digest "))
    verify_equal(wv_freeze.main(["check", *protocol]), 0)
    (repo / PACKAGE / "tasks.json").write_text("[]\n", encoding="utf-8")
    verify_equal(wv_freeze.main(["check", *protocol]), 1)
    verify("1 problems" in capsys.readouterr().out)
    verify_equal(wv_freeze.main(["check", "--protocol", str(tmp_path / "none.json")]), 2)


def test_the_committed_tree_equals_the_manifest_of_a_frozen_protocol() -> None:
    cfg = json.loads((wv_freeze.HERE / "protocol.json").read_text(encoding="utf-8"))
    verify_equal(wv_freeze.problems(cfg, wv_freeze.REPO), [])
