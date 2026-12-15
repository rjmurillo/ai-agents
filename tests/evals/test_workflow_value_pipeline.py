"""Tests for the jail, the rubric calibration, the A/A spread report, and judge notes.

They cover `wv_arms.jail`, `wv_arms.jail_binds`, `wv_pipeline.calibration_cases`,
`wv_pipeline.calibrate`, `wv_pipeline.spread_report`, and `wv_judge.reply_notes`
in evals/workflow_value. No test starts a model or a jailed process.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_checks, wv_fixture, wv_jail
from evals.workflow_value import wv_judge as judge
from evals.workflow_value import wv_observe as observer
from evals.workflow_value import wv_pipeline as pipeline
from evals.workflow_value.forge import proc
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow_value"

TASKS: Doc = {
    "pilot_fixtures": ["p"],
    "scored_fixtures": ["a", "b"],
    "tracks": {
        "t1": {"deliverable": "ONE.md", "rubric": [{"id": "r1", "text": "x"}]},
        "t2": {"deliverable": "TWO.md", "rubric": [{"id": "r2", "text": "y"}]},
    },
}


def fixture(name: str) -> Doc:
    return {"name": name, "reference": {"ONE.md": [f"{name} one"], "TWO.md": [f"{name} two"]}}


@pytest.fixture
def fixtures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_fixture, "load", fixture)


def launch() -> Json:
    return arms.Launch(["claude", "-p"], {"HOME": "/sandbox/home"}, "prompt", "/plugin")


def test_jail_wraps_the_launch_and_keeps_env_stdin_and_plugin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    jailed = arms.jail(launch(), Path("/sandbox"), [Path("/tools/a")], home=Path("/home/dev"))
    verify_equal(jailed.argv[0], "/usr/bin/bwrap")
    verify_equal(jailed.argv[-2:], ["claude", "-p"])
    verify_equal(jailed.argv[jailed.argv.index("--") + 1 :], ["claude", "-p"])
    verify_equal(jailed.env, {"HOME": "/sandbox/home"})
    verify_equal(jailed.stdin, "prompt")
    verify_equal(jailed.plugin_root, "/plugin")


def test_jail_mounts_root_read_only_hides_home_and_tmp_and_binds_only_the_sandbox_writable(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail(launch(), Path("/sandbox"), [Path("/tools/a")], home=Path("/home/dev")).argv
    text = " ".join(argv[: argv.index("--")])
    verify("--ro-bind / /" in text)
    verify("--tmpfs /home/dev" in text)
    # The jail hides these system folders, so the test needs their real paths as data.
    hidden = (Path(os.sep, "tmp"), Path(os.sep, "var", "tmp"), Path(os.sep, "run"))
    for folder in hidden:
        verify(f"--tmpfs {folder} " in text)
    verify("--ro-bind /tools/a /tools/a" in text)
    verify("--unshare-pid" in argv)
    verify("--die-with-parent" in argv)
    verify({"--unshare-ipc", "--unshare-uts", "--unshare-cgroup-try"} <= set(argv))
    verify("--new-session" in argv)
    verify("--chdir /sandbox/work" in text)
    writable = [argv[i + 1] for i, word in enumerate(argv) if word == "--bind"]
    verify_equal(writable, ["/sandbox"])
    verify("--unshare-net" not in argv)


def test_jail_orders_mounts_so_that_later_ones_show_inside_the_hidden_home(
    monkeypatch: pytest.MonkeyPatch,
):
    # bwrap applies mounts in order. The empty home must come before the
    # read-only tool folders and the sandbox, or it would cover them.
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail(
        launch(), Path("/home/dev/runs/s1"), [Path("/home/dev/tools")], home=Path("/home/dev")
    ).argv
    hide = argv.index("/home/dev")
    tool = argv.index("/home/dev/tools")
    box = argv.index("/home/dev/runs/s1")
    verify_equal(argv[hide - 1], "--tmpfs")
    verify(hide < tool < box)


def test_jail_shows_a_kept_folder_again_only_when_it_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # A kept folder sits under a hidden one, so its mount must come later.
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    kept = tmp_path / "run" / "resolve"
    kept.mkdir(parents=True)
    monkeypatch.setattr(wv_jail, "JAIL_HIDDEN", (str(tmp_path / "run"),))
    monkeypatch.setattr(wv_jail, "JAIL_KEPT", (str(kept), str(tmp_path / "run" / "absent")))
    argv = arms.jail(launch(), Path("/sandbox"), [], home=Path("/home/dev")).argv
    text = " ".join(argv)
    verify(f"--ro-bind {kept} {kept}" in text)
    verify("absent" not in text)
    verify(argv.index(str(tmp_path / "run")) < argv.index(str(kept)))


def test_jail_without_bwrap_raises(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(HarnessError, match="bwrap"):
        arms.jail(launch(), Path("/sandbox"), [])


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_jail_binds_lists_assets_and_tool_folders_that_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    export = tmp_path / "arms" / "sha" / "export"
    venv_bin = tmp_path / "venv" / "bin"
    py_home = tmp_path / "py" / "bin"
    tool_bin = tmp_path / "tools" / "bin"
    node_bin = tmp_path / "node" / "bin"
    for folder in (export, venv_bin, py_home, tool_bin, node_bin):
        folder.mkdir(parents=True)
    (py_home / "python3").write_text("", encoding="utf-8")
    (venv_bin / "python").symlink_to(py_home / "python3")
    (tool_bin / "claude").write_text("", encoding="utf-8")
    (node_bin / "node").write_text("", encoding="utf-8")
    found = {"claude": str(tool_bin / "claude"), "node": str(node_bin / "node")}
    monkeypatch.setattr(shutil, "which", found.get)
    assets = arms.Assets("sha", export, None, None, str(venv_bin / "python"), venv_bin)
    binds = arms.jail_binds(assets, "toolkit")
    verify_equal(binds, sorted(binds))
    verify_equal(
        set(binds),
        {
            export,
            tmp_path / "venv",
            tmp_path / "py",
            tool_bin,
            node_bin,
            tmp_path / "node",
        },
    )


@pytest.mark.usefixtures("fixtures")
def test_calibration_cases_pair_each_reference_with_the_next_fixture():
    cases = pipeline.calibration_cases(TASKS, ["p", "a", "b"])
    verify_equal(len(cases), 3 * 2 * 2)
    by_id = {case["run_id"]: case for case in cases}
    verify_equal(by_id["p-t1-ref"]["observation"]["deliverable"], "p one\n")
    verify_equal(by_id["p-t1-swap"]["observation"]["deliverable"], "a one\n")
    verify_equal(by_id["b-t2-swap"]["observation"]["deliverable"], "p two\n")
    verify_equal(
        by_id["a-t2-ref"],
        {
            "run_id": "a-t2-ref",
            "fixture": "a",
            "track": "t2",
            "kind": "ref",
            "observation": {"deliverable": "a two\n"},
        },
    )


def run_calibrate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict: Json
) -> tuple[list[str], list[str]]:
    seen: list[str] = []

    def fake(folder: Path, record: Doc, _tasks: Json, _cfg: Json) -> Doc:
        seen.append(record["run_id"])
        result = verdict(record)
        (folder / "judge.json").write_text(json.dumps(result), encoding="utf-8")
        return dict(result)

    monkeypatch.setattr(pipeline, "judge_one", fake)
    return pipeline.calibrate(tmp_path, TASKS, {}, 2), seen


@pytest.mark.usefixtures("fixtures")
def test_calibrate_passes_when_references_pass_and_swaps_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def verdict(record: Doc) -> Doc:
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    wrong, seen = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(wrong, [])
    verify_equal(len(seen), 12)


@pytest.mark.usefixtures("fixtures")
def test_calibrate_names_a_failed_reference_a_passed_swap_and_a_judge_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def verdict(record: Doc) -> Doc:
        if record["run_id"] == "a-t1-ref":
            return {"items": {"r1": False}, "fault": ""}
        if record["run_id"] == "b-t2-swap":
            return {"items": {"r2": True}, "fault": ""}
        if record["run_id"] == "p-t1-ref":
            return {"items": None, "fault": "judge call timed out"}
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    wrong, _ = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(
        sorted(wrong),
        [
            "a-t1-ref: reference fails ['r1']",
            "b-t2-swap: a wrong deliverable passes every item",
            "p-t1-ref: judge fault: judge call timed out",
        ],
    )


@pytest.mark.usefixtures("fixtures")
def test_calibrate_reuses_a_stored_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def verdict(record: Doc) -> Doc:
        rubric_id = "r1" if record["track"] == "t1" else "r2"
        return {"items": {rubric_id: record["kind"] == "ref"}, "fault": ""}

    run_calibrate(tmp_path, monkeypatch, verdict)
    wrong, seen = run_calibrate(tmp_path, monkeypatch, verdict)
    verify_equal(wrong, [])
    verify_equal(seen, [])


def row(**overrides: Json) -> Doc:
    base: Doc = {
        "harness": "claude",
        "arm": "base",
        "fixture": "f1",
        "track": "t1",
        "rep": 1,
        "attempt": 1,
        "void": None,
        "tokens": 100,
        "accepted": True,
    }
    return {**base, **overrides}


def test_spread_report_uses_one_arm_keeps_void_runs_and_splits_harnesses():
    rows = [
        row(rep=1),
        row(rep=2),
        row(rep=3, void="foreign model", tokens=9000, accepted=False),
        row(arm="toolkit", tokens=5000),
        row(harness="codex", track="t2", tokens=70),
    ]
    report = pipeline.spread_report(rows, "base", pipeline.Resample(size=2, draws=30, seed=5))
    verify_equal(sorted(report), ["claude", "codex"])
    cell = report["claude"]["t1"]
    verify_equal(cell["pool"], 3)
    verify_equal(cell["accepted"], 2)
    verify("ratios" not in cell)
    verify(max(cell["quantiles"].values()) > 1.0)  # the void run costs 9000 against 100
    verify_equal(sorted(cell["quantiles"]), sorted(str(q) for q in pipeline.SPREAD_QUANTILES))
    verify_equal(report["codex"]["t2"]["pool"], 1)


def test_spread_report_scores_only_the_last_attempt_of_a_slot():
    rows = [row(attempt=1, void="harness fault", tokens=1), row(attempt=2, tokens=300)]
    cell = pipeline.spread_report(rows, "base", pipeline.Resample(size=1, draws=5, seed=1))[
        "claude"
    ]["t1"]
    verify_equal(cell["pool"], 1)


def test_spread_report_with_no_run_of_the_arm_is_empty():
    sample = pipeline.Resample(size=2, draws=5, seed=1)
    verify_equal(pipeline.spread_report([row(arm="toolkit")], "base", sample), {})


def call_output(reply: str) -> str:
    return json.dumps({"result": reply})


@pytest.mark.parametrize(
    ("stdout", "expected"),
    [
        (call_output('{"items": {"a": false}, "notes": "a: no cause given"}'), "a: no cause given"),
        (call_output('Here: {"items": {"a": true}, "notes": ""} done'), ""),
        (call_output('{"items": {"a": true}}'), ""),
        (call_output('{"items": {"a": true}, "notes": 7}'), ""),
        (call_output("no object here"), ""),
        (call_output("{broken"), ""),
        ("not json", ""),
        ("[1, 2]", ""),
    ],
)
def test_reply_notes(stdout: str, expected: str):
    verify_equal(judge.reply_notes(stdout), expected)


def test_reply_notes_is_cut_to_600_characters():
    stdout = call_output(json.dumps({"items": {}, "notes": "n" * 900}))
    verify_equal(judge.reply_notes(stdout), "n" * 600)


def test_main_spread_prints_the_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    rows = tmp_path / "runs.jsonl"
    rows.write_text("".join(json.dumps(row(rep=i)) + "\n" for i in (1, 2)), encoding="utf-8")
    code = pipeline.main(["spread", "--rows", str(rows), "--size", "2", "--draws", "10"])
    verify_equal(code, 0)
    verify_equal(json.loads(capsys.readouterr().out)["claude"]["t1"]["pool"], 2)


def test_jail_command_without_network_or_writable_folder(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail_command(
        ["python", "x.py"], [Path("/box")], arms.JailSpace(home=Path("/home/dev"))
    )
    verify("--bind" not in argv)
    verify("--unshare-net" not in argv)
    verify_equal(argv[argv.index("--chdir") + 1], "/")
    closed = arms.jail_command(
        ["python", "x.py"], [], arms.JailSpace(home=Path("/home/dev")), network=False
    )
    verify("--unshare-net" in closed[: closed.index("--")])
    verify_equal(closed[closed.index("--") + 1 :], ["python", "x.py"])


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
