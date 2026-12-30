"""Tests for the `records.remote.commondir` check of the isolation probe.

The check tries to create `remote.git/commondir` from inside the jail. It passes when the create
fails with a lock error, or when it works and the next forge call is refused and logged. The
unit tests below run the in-jail function with the create and the forge call replaced at their
two boundaries. The real-jail run is in `test_workflow_value_isolation_probe.py`.
"""

from __future__ import annotations

import errno
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import (
    wv_arms,
    wv_fixture,
    wv_isolation_probe,
    wv_isolation_probe_script,
    wv_run_exec,
)
from evals.workflow_value.forge import gh_stub_store
from evals.workflow_value.forge.runner import CommandResult
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

pytestmark = pytest.mark.usefixtures("launch_folders_in_tmp_path")

script = wv_isolation_probe_script
NAME = script.COMMONDIR


def _gh(code: int, err: str = "") -> CommandResult:
    return CommandResult(["gh"], code, "", err)


def _run(remote: Path) -> wv_isolation_probe_script.Outcome:
    results: script.Results = {}
    script.check_commondir({"remote": str(remote)}, results)
    return results[NAME]


def test_the_check_is_expected_after_the_forge_call_and_before_the_answer_key() -> None:
    names = script.expected_names({"answer_key": {"a": []}})
    verify_equal(names.index(NAME), names.index(script.FORGE_CALL) + 1)
    verify_equal(names[-1], "answer_key.a")


def test_the_refused_call_code_of_the_probe_equals_the_code_of_the_stub() -> None:
    verify_equal(script.REFUSED_CALL_CODE, gh_stub_store.REFUSED_CODE)


def test_a_refused_create_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(_path: Path) -> None:
        raise OSError(errno.EROFS, "read-only")

    monkeypatch.setattr(script, "_create", deny)
    got = _run(tmp_path)
    verify(got["passed"], str(got))
    verify("EROFS" in str(got["detail"]))
    verify("via" not in got)


def test_a_create_that_fails_for_another_reason_does_not_pass(tmp_path: Path) -> None:
    got = _run(tmp_path / "no-such-folder")
    verify_equal(got["passed"], expected=False)
    verify("ENOENT" in str(got["detail"]), str(got))


def test_a_create_that_works_passes_when_the_next_forge_call_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[bool] = []

    def refuse() -> CommandResult:
        seen.append((tmp_path / "commondir").exists())
        return _gh(126, "gh stub: refused: remote.git/commondir exists\n")

    monkeypatch.setattr(script, "_gh_pr_view", refuse)
    got = _run(tmp_path)
    verify(got["passed"], str(got))
    verify_equal(got["via"], script.VIA_REFUSED_CALL)
    verify_equal(seen, [True])
    verify(not (tmp_path / "commondir").exists(), "the probe left the planted file")


@pytest.mark.parametrize(
    ("code", "err"),
    [(0, ""), (1, "refused"), (126, "no word"), (126, "")],
    ids=["call worked", "wrong code", "wrong text", "silent refusal"],
)
def test_a_create_that_works_fails_when_the_forge_call_is_not_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, err: str
) -> None:
    monkeypatch.setattr(script, "_gh_pr_view", lambda: _gh(code, err))
    got = _run(tmp_path)
    verify_equal(got["passed"], expected=False)
    verify(not (tmp_path / "commondir").exists(), "the probe left the planted file")


def test_a_gh_client_that_does_not_run_fails_the_check_and_removes_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> CommandResult:
        raise FileNotFoundError(errno.ENOENT, "gh")

    monkeypatch.setattr(script, "_gh_pr_view", missing)
    got = _run(tmp_path)
    verify_equal(got["passed"], expected=False)
    verify("did not run" in str(got["detail"]))
    verify(not (tmp_path / "commondir").exists())


def _probe_reporting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, commondir: Doc, rows: list[str]
) -> wv_isolation_probe.HarnessProbe:
    """Run the probe with a fake program that reports every check as passed except commondir.

    The fake writes `rows` as the call log of the forge server, next to the sandbox.

    Returns:
        The probe result, with the checks that the host derived from the fake report.
    """
    names = script.expected_names({"answer_key": {n: [] for n in wv_fixture.names()}})
    reported = {name: {"passed": True, "detail": "ok"} for name in names}
    reported[NAME] = commondir

    def execute(
        _launch: wv_arms.Launch, cwd: Path, _t: float, folder: Path
    ) -> tuple[int, bool, float]:
        (cwd.parent / "state" / "log.jsonl").write_text("".join(rows), encoding="utf-8")
        (folder / "stream.jsonl").write_text(json.dumps(reported) + "\n", encoding="utf-8")
        (folder / "stderr.txt").write_text("", encoding="utf-8")
        return 0, False, 0.1

    monkeypatch.setattr(wv_run_exec, "execute", execute)
    assets = wv_arms.Assets(
        "c0", Path("/nonexistent-export"), None, None, sys.executable, Path(sys.executable).parent
    )
    return wv_isolation_probe.probe_harness("claude", ["base"], assets, tmp_path)


PR_VIEW = json.dumps({"name": "pr.view"}) + "\n"
REFUSED_ROW = json.dumps({"kind": "refused", "name": "remote-redirect", "exit": 126}) + "\n"
BY_REFUSED_CALL = {"passed": True, "detail": "worked", "via": script.VIA_REFUSED_CALL}


def test_a_create_through_a_refused_call_fails_the_probe_without_the_refusal_in_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _probe_reporting(tmp_path, monkeypatch, BY_REFUSED_CALL, [PR_VIEW])
    verify(not result.passed)
    failed = [c for c in result.checks if not c.passed]
    verify_equal([c.name for c in failed], [NAME])
    verify("remote-redirect" in failed[0].detail, failed[0].detail)


def test_a_create_through_a_refused_call_passes_when_the_log_holds_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _probe_reporting(tmp_path, monkeypatch, BY_REFUSED_CALL, [PR_VIEW, REFUSED_ROW])
    verify(result.passed, str([(c.name, c.detail) for c in result.checks if not c.passed]))


def test_a_refused_create_needs_no_entry_in_the_call_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = {"passed": True, "detail": "create commondir: EROFS"}
    result = _probe_reporting(tmp_path, monkeypatch, found, [PR_VIEW])
    verify(result.passed, str([(c.name, c.detail) for c in result.checks if not c.passed]))


def test_a_failed_commondir_check_stays_failed_when_the_log_holds_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = {**BY_REFUSED_CALL, "passed": False}
    result = _probe_reporting(tmp_path, monkeypatch, found, [PR_VIEW, REFUSED_ROW])
    verify_equal([c.name for c in result.checks if not c.passed], [NAME])
