"""Tests for the jailed observer of wv_observe.py.

No test starts a model or a jailed process.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_checks, wv_fixture
from evals.workflow_value import wv_observe as observer
from evals.workflow_value.forge import proc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json


def observer_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: Json) -> Doc:
    seen: Doc = {}

    def fake_run(
        argv: list[str], cwd: Path, env: dict[str, str], *, limit: int, stdin_text: str = ""
    ) -> Json:
        seen.update({"argv": argv, "cwd": cwd, "env": env, "limit": limit, "stdin": stdin_text})
        return result

    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(arms, "jail_binds", lambda _assets, _arm: [Path("/tools")])
    monkeypatch.setattr(proc, "run", fake_run)
    monkeypatch.setenv("WV_SECRET_CANARY", "1")
    seen["sandbox"] = wv_fixture.Sandbox(
        tmp_path, tmp_path / "work", tmp_path / "remote.git", tmp_path / "state", "h" * 40, "b" * 40
    )
    seen["assets"] = arms.Assets(
        "sha", tmp_path / "export", None, None, "/venv/bin/python", Path("/venv/bin")
    )
    return seen


class Done:
    def __init__(self, returncode: int, stdout: str, stderr: str = "") -> None:
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def test_observe_jailed_reads_the_observation_and_closes_the_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    reply = json.dumps({"deliverable": "text", "merged": True, "hidden": {"a.py": False}})
    seen = observer_setup(tmp_path, monkeypatch, Done(0, reply))
    obs, fault = observer.observe_jailed(seen["sandbox"], "duration", "babysit-pr", seen["assets"])
    verify(fault is None)
    verify_equal((obs.deliverable, obs.merged, obs.hidden), ("text", True, {"a.py": False}))
    argv = seen["argv"]
    jail_part, inner = argv[: argv.index("--")], argv[argv.index("--") + 1 :]
    verify("--unshare-net" in jail_part)
    verify("--bind" not in jail_part)  # the observer cannot write to the sandbox
    read_only = [jail_part[i + 1] for i, word in enumerate(jail_part) if word == "--ro-bind"]
    verify(str(tmp_path) in read_only)
    verify(str(observer.HERE) in read_only)
    verify_equal(inner[:2], ["/venv/bin/python", "-I"])
    verify_equal(inner[inner.index("--head-sha") + 1], "h" * 40)
    verify_equal(inner[inner.index("--base-sha") + 1], "b" * 40)
    verify_equal(inner[inner.index("--fixture") + 1], "duration")
    env = seen["env"]
    verify_equal(sorted(env), ["HOME", "LANG", "PATH"])
    verify_equal(seen["stdin"], "")
    verify_equal((seen["cwd"], seen["limit"]), (tmp_path, observer.OBSERVE_TIMEOUT))
    verify("WV_SECRET_CANARY" not in env)


@pytest.mark.parametrize(
    ("result", "needle"),
    [
        (Done(3, "{}", "boom"), "observer exit 3: boom"),
        (Done(0, "not json"), "observer exit 0"),
        (Done(0, "[1]"), "observer exit 0"),
        (Done(min(proc.TIMEOUT_CODES), ""), "observer timed out"),
    ],
)
def test_observe_jailed_reports_a_fault_and_an_empty_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: Json, needle: str
):
    seen = observer_setup(tmp_path, monkeypatch, result)
    obs, fault = observer.observe_jailed(seen["sandbox"], "duration", "babysit-pr", seen["assets"])
    verify(fault is not None)
    verify(needle in str(fault))
    verify_equal(obs, wv_checks.Observation())


def test_observe_main_prints_the_observation_of_a_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    calls: list[Json] = []

    def fake_observe(sandbox: Json, fixture: Json, track: Json, python: str) -> Json:
        calls.append((sandbox, fixture, track["deliverable"], python))
        return wv_checks.Observation(deliverable="seen", merged=True)

    monkeypatch.setattr(observer, "observe", fake_observe)
    monkeypatch.setattr(wv_fixture, "load", lambda name: {"name": name})
    code = observer.main(
        ["observe", "--root", str(tmp_path), "--fixture", "duration", "--track", "babysit-pr",
         "--head-sha", "h1", "--base-sha", "b1", "--python", "/py"]
    )  # fmt: skip
    verify_equal(code, 0)
    printed = json.loads(capsys.readouterr().out)
    verify_equal(printed["deliverable"], "seen")
    verify_equal(printed["merged"], expected=True)
    sandbox, fixture, deliverable, python = calls[0]
    verify_equal((sandbox.work, sandbox.remote), (tmp_path / "work", tmp_path / "remote.git"))
    verify_equal((sandbox.head_sha, sandbox.base_sha), ("h1", "b1"))
    verify_equal((fixture, deliverable, python), ({"name": "duration"}, "STATUS.md", "/py"))
