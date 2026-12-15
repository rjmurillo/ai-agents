"""Tests for evals/workflow_value/wv_report_inputs.py: the freeze hashes of task files.

`wv_replicate` and `wv_report` refuse a task or splits file that differs from the hash
that the frozen protocol recorded, and `wv_replicate` refuses a protocol that is not frozen.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_replicate, wv_report
from evals.workflow_value.wv_freeze import fields_digest
from evals.workflow_value.wv_report_inputs import SPLITS_KEY, TASKS_KEY, freeze_problems
from tests.evals.workflow_value_replicate_support import (
    DATE,
    FREEZE,
    RUN1_ROWS,
    frozen_protocol,
    run_argv,
    task_hashes,
    with_frozen,
)
from tests.evals.workflow_value_support import EVAL_DIR
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

REFUSED = 2


def _changed_tasks(folder: Path) -> Path:
    path = folder / "tasks-changed.json"
    path.write_text((EVAL_DIR / "tasks.json").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    return path


def _changed_splits(folder: Path) -> Path:
    splits = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
    tags = splits["task_tags"]
    one, two = next((a, b) for a in tags for b in tags if tags[a] != tags[b])
    tags[one], tags[two] = tags[two], tags[one]
    path = folder / "splits-changed.json"
    path.write_text(json.dumps(splits), encoding="utf-8")
    return path


def _crlf_copy(source: str, folder: Path) -> Path:
    path = folder / f"crlf-{source}"
    text = (EVAL_DIR / source).read_text(encoding="utf-8").replace("\r\n", "\n")
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    return path


def _replicate(tmp_path: Path, second: dict, *extra: str) -> list[str]:
    return [*run_argv(tmp_path, second, tmp_path / "x.md"), *extra]


def _report_argv(tmp_path: Path, cfg: dict, *extra: str) -> list[str]:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(cfg), encoding="utf-8")
    argv = ["--rows", str(RUN1_ROWS), "--protocol", str(protocol), "--out", str(tmp_path / "out")]
    return [*argv, "--freeze-commit", FREEZE, "--date", DATE, *extra]


def _errors(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.strip().splitlines()


def test_replicate_refuses_a_tasks_file_that_differs_from_the_freeze(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _replicate(tmp_path, frozen_protocol(), "--tasks", str(_changed_tasks(tmp_path)))
    verify_equal(wv_replicate.main(argv), REFUSED)
    lines = _errors(capsys)
    verify(lines[0].startswith("error: run 'run 1': "), lines[0])
    verify(TASKS_KEY in lines[0] and "freeze recorded" in lines[0], lines[0])
    verify(not (tmp_path / "x.md").exists(), "no file for a changed tasks file")


def test_replicate_refuses_a_splits_file_that_differs_from_the_freeze(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _replicate(tmp_path, frozen_protocol(), "--splits", str(_changed_splits(tmp_path)))
    verify_equal(wv_replicate.main(argv), REFUSED)
    lines = _errors(capsys)
    verify(lines[0].startswith("error: run 'run 1': "), lines[0])
    verify(SPLITS_KEY in lines[0] and TASKS_KEY not in lines[0], lines[0])
    verify(not (tmp_path / "x.md").exists(), "no file for a changed splits file")


def test_replicate_names_the_run_whose_hash_is_wrong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    second = with_frozen(frozen_protocol(), files={**task_hashes(), SPLITS_KEY: "0" * 64})
    verify_equal(wv_replicate.main(_replicate(tmp_path, second)), REFUSED)
    lines = _errors(capsys)
    verify_equal(len(lines), 1)
    verify(lines[0].startswith("error: run 'run 2': ") and SPLITS_KEY in lines[0], lines[0])


@pytest.mark.parametrize("key", [TASKS_KEY, SPLITS_KEY])
def test_replicate_refuses_a_frozen_protocol_with_no_hash_for_a_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], key: str
) -> None:
    files = {k: v for k, v in task_hashes().items() if k != key}
    verify_equal(
        wv_replicate.main(_replicate(tmp_path, with_frozen(frozen_protocol(), files=files))),
        REFUSED,
    )
    lines = _errors(capsys)
    verify(lines[0].startswith("error: run 'run 2': "), lines[0])
    verify(f"holds no hash for {key}" in lines[0], lines[0])
    verify(not (tmp_path / "x.md").exists())


def test_replicate_refuses_a_frozen_protocol_with_no_frozen_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = {k: v for k, v in frozen_protocol().items() if k != "frozen"}
    verify_equal(wv_replicate.main(_replicate(tmp_path, bare)), REFUSED)
    verify("has no `frozen` block" in capsys.readouterr().err)
    verify(not (tmp_path / "x.md").exists())


def test_replicate_accepts_files_with_the_recorded_hashes(tmp_path: Path) -> None:
    tasks, splits = _crlf_copy("tasks.json", tmp_path), _crlf_copy("splits.json", tmp_path)
    argv = _replicate(tmp_path, frozen_protocol(), "--tasks", str(tasks), "--splits", str(splits))
    verify_equal(wv_replicate.main(argv), 0)
    verify((tmp_path / "x.md").is_file())


@pytest.mark.parametrize("which", [0, 1])
def test_replicate_refuses_a_run_with_a_draft_protocol(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], which: int
) -> None:
    draft = {**frozen_protocol(), "status": "draft"}
    argv = _replicate(tmp_path, draft if which else frozen_protocol())
    if not which:
        first = tmp_path / "first.json"
        first.write_text(json.dumps(draft), encoding="utf-8")
    verify_equal(wv_replicate.main(argv), REFUSED)
    lines = _errors(capsys)
    verify(lines[0].startswith(f"error: run 'run {which + 1}': "), lines[0])
    verify("not frozen" in lines[0], lines[0])
    verify(not (tmp_path / "x.md").exists())


def test_report_refuses_a_frozen_protocol_with_a_changed_splits_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _report_argv(tmp_path, frozen_protocol(), "--splits", str(_changed_splits(tmp_path)))
    verify_equal(wv_report.main(argv), REFUSED)
    lines = _errors(capsys)
    verify(lines[0].startswith("error: ") and SPLITS_KEY in lines[0], lines[0])
    verify(not (tmp_path / "out").exists(), "no report for a changed splits file")


def test_report_refuses_a_frozen_protocol_with_a_changed_tasks_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _report_argv(tmp_path, frozen_protocol(), "--tasks", str(_changed_tasks(tmp_path)))
    verify_equal(wv_report.main(argv), REFUSED)
    verify(TASKS_KEY in capsys.readouterr().err)
    verify(not (tmp_path / "out").exists())


def test_report_refuses_a_frozen_protocol_with_no_hash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = {k: v for k, v in frozen_protocol().items() if k != "frozen"}
    verify_equal(wv_report.main(_report_argv(tmp_path, bare)), REFUSED)
    verify("has no `frozen` block" in capsys.readouterr().err)
    verify(not (tmp_path / "out").exists())


def test_report_accepts_files_with_the_recorded_hashes(tmp_path: Path) -> None:
    tasks, splits = _crlf_copy("tasks.json", tmp_path), _crlf_copy("splits.json", tmp_path)
    argv = _report_argv(tmp_path, frozen_protocol(), "--tasks", str(tasks), "--splits", str(splits))
    verify_equal(wv_report.main(argv), 0)
    verify((tmp_path / "out" / "report.md").is_file())


def test_report_with_no_splits_checks_the_tasks_file_only(tmp_path: Path) -> None:
    changed = str(_changed_splits(tmp_path))
    argv = _report_argv(tmp_path, frozen_protocol(), "--no-splits", "--splits", changed)
    verify_equal(wv_report.main(argv), 0)


def test_report_keeps_working_for_a_draft_protocol(tmp_path: Path) -> None:
    draft = {k: v for k, v in frozen_protocol().items() if k != "frozen"} | {"status": "draft"}
    argv = _report_argv(tmp_path, draft, "--splits", str(_changed_splits(tmp_path)), "--no-splits")
    verify_equal(wv_report.main(argv), 0)
    verify("pilot" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8"))


def test_a_draft_protocol_has_no_freeze_problem(tmp_path: Path) -> None:
    draft = {"status": "draft"}
    verify_equal(freeze_problems("r", draft, _changed_tasks(tmp_path), None), [])


def _stamped(cfg: dict, **change: Json) -> dict:
    """Apply `change` to a protocol whose `frozen.protocol` was set before the change.

    Returns:
        The changed protocol, so each changed field is a drift from the freeze.
    """
    return {**cfg, **change}


def _check(cfg: dict, tasks: Path | None = None) -> list[str]:
    return freeze_problems("r1", cfg, tasks or EVAL_DIR / "tasks.json", EVAL_DIR / "splits.json")


def test_an_untouched_frozen_protocol_has_no_freeze_problem() -> None:
    verify_equal(_check(_stamped(frozen_protocol())), [])


def test_a_frozen_protocol_with_a_changed_field_is_refused() -> None:
    cfg = _stamped(frozen_protocol(), probe_timeout_s=1)
    found = _check(cfg)
    verify_equal(len(found), 1)
    want = cfg["frozen"]["protocol"][:12]
    verify("r1" in found[0] and fields_digest(cfg)[:12] in found[0] and want in found[0], found[0])


def test_the_field_check_comes_before_the_file_checks(tmp_path: Path) -> None:
    found = _check(_stamped(frozen_protocol(), probe_timeout_s=1), _changed_tasks(tmp_path))
    verify_equal(len(found), 2)
    verify("protocol fields" in found[0] and TASKS_KEY in found[1], str(found))


def test_a_frozen_protocol_with_no_protocol_digest_is_refused() -> None:
    cfg = frozen_protocol()
    found = _check({**cfg, "frozen": {"files": cfg["frozen"]["files"]}})
    verify_equal(len(found), 1)
    verify("r1" in found[0] and "none" in found[0], found[0])


def test_a_draft_protocol_with_a_stale_digest_has_no_freeze_problem() -> None:
    verify_equal(_check(_stamped(frozen_protocol(), status="draft", probe_timeout_s=1)), [])
