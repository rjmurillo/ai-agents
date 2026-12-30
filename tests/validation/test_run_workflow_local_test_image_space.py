"""Tests for the free-disk check that runs before ``gh act`` can pull its image.

``docker`` and ``gh act`` are always mocked: a real pull is about 20 GB.
"""

from __future__ import annotations

import json
import sys
from collections import namedtuple
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_VALIDATION_DIR = str(REPO_ROOT / "scripts" / "validation")
if _VALIDATION_DIR not in sys.path:
    sys.path.insert(0, _VALIDATION_DIR)

import run_workflow_local_test as w

WF = ".github/workflows/x.yml"
GB = 10**9
Usage = namedtuple("Usage", "total used free")


class Host:
    """A fake container host. Records the docker and ``gh act`` commands."""

    def __init__(self, root: Path) -> None:
        self.info: tuple[int, str, str] = (0, json.dumps({"DockerRootDir": str(root)}), "")
        self.image_rc = 1
        self.image_platform = "linux/amd64"
        self.free = 500 * GB
        self.free_at: dict[str, int] = {}
        self.act_rc = 0
        self.measured: list[str] = []
        self.commands: list[list[str]] = []

    def run(self, cmd, *, timeout, cwd=None, env=None):
        self.commands.append(list(cmd))
        if cmd[:2] == ["docker", "info"]:
            return self.info
        if cmd[:3] == ["docker", "image", "inspect"]:
            assert cmd[3] == w._ACT_RUNNER_IMAGE
            return self.image_rc, "" if self.image_rc else f"{self.image_platform}\n", ""
        assert cmd[:2] == ["gh", "act"], f"unexpected command {cmd}"
        return self.act_rc, "", "boom" if self.act_rc else ""

    def disk_usage(self, path):
        self.measured.append(str(path))
        free = self.free_at.get(str(path), self.free)
        return Usage(1000 * GB, 1000 * GB - free, free)

    @property
    def full_runs(self) -> list[list[str]]:
        return [cmd for cmd in self.commands if cmd[:2] == ["gh", "act"]]


@pytest.fixture
def host(monkeypatch, tmp_path):
    """Every tool is present, the static stages pass, and the full stage is real."""
    wf = tmp_path / WF
    wf.parent.mkdir(parents=True)
    wf.write_text(
        "on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: 'true'\n",
        encoding="utf-8",
    )
    fake = Host(tmp_path)
    monkeypatch.setattr(w, "_have", lambda tool: True)
    monkeypatch.setattr(w, "_gh_act_available", lambda: True)
    monkeypatch.setattr(w, "_docker_ready", lambda: True)
    monkeypatch.setattr(w, "_actionlint_stage", lambda f, r: w.StageResult("actionlint", True))
    monkeypatch.setattr(w, "_act_dryrun_stage", lambda f, r: w.StageResult("gh act -n", True))
    monkeypatch.setattr(w, "_run", fake.run)
    monkeypatch.setattr(w.shutil, "disk_usage", fake.disk_usage)
    monkeypatch.setattr(w, "_CONTAINERD_ROOT", tmp_path / "containerd")
    for name in (w._BYPASS_ENV, "ACT", "CI", "CLAUDECODE", "CODESPACES"):
        monkeypatch.delenv(name, raising=False)
    return fake


def test_short_space_without_the_image_stops_before_act(host, tmp_path):
    host.free = 50 * GB

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert host.full_runs == []
    assert "50.0 GB free" in r.note
    assert "80.0 GB" in r.note
    assert str(tmp_path) in r.note
    assert w._ACT_RUNNER_IMAGE in r.note
    assert "Free up space there" in r.note
    assert "docker pull" not in r.note
    assert f"{w._BYPASS_ENV}=true" in r.note


def test_short_space_is_not_degraded_to_a_pass_in_a_claude_session(host, monkeypatch, tmp_path):
    # A tool gap degrades to exit 0 under CLAUDECODE. Short space must not: that
    # would let the push through with neither a run nor a skip decision.
    monkeypatch.setenv("CLAUDECODE", "1")
    host.free = 50 * GB

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert r.degraded is False


@pytest.mark.parametrize(
    ("free", "exit_code"),
    [(80 * GB - 1, 3), (80 * GB, 0)],
)
def test_the_limit_is_inclusive(host, tmp_path, free, exit_code):
    host.free = free
    assert w.run_local_test([WF], tmp_path).exit_code == exit_code
    assert len(host.full_runs) == (1 if exit_code == 0 else 0)


def test_enough_space_runs_act_with_its_default_pull(host, tmp_path):
    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 0
    assert host.full_runs == [["gh", "act", "-W", WF]]
    assert r.stages[-1].detail == ""


def test_short_space_with_the_image_runs_act_without_a_pull(host, tmp_path):
    # act pulls a moved tag even when the image is present, so a present image
    # alone does not stop a download.
    host.free = 25 * GB
    host.image_rc = 0

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 0
    assert host.full_runs == [["gh", "act", "--pull=false", "-W", WF]]
    assert r.stages[-1].detail.startswith("[WARN] ")
    assert "25.0 GB free" in r.stages[-1].detail


def test_short_space_with_an_image_of_another_platform_stops_before_act(host, tmp_path):
    # act pulls when the local image is not the platform that .actrc names, and
    # --pull=false does not stop that.
    host.free = 25 * GB
    host.image_rc = 0
    host.image_platform = "linux/arm64"

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert host.full_runs == []


def test_act_platform_is_the_actrc_architecture():
    actrc = (REPO_ROOT / ".actrc").read_text(encoding="utf-8").splitlines()
    assert f"--container-architecture={w._ACT_PLATFORM}" in actrc


def test_a_failed_run_without_a_pull_keeps_its_failure_detail(host, tmp_path):
    host.free = 25 * GB
    host.image_rc = 0
    host.act_rc = 1

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 1
    assert r.stages[-1].detail.startswith("[WARN] ")
    assert "boom" in r.stages[-1].detail


@pytest.mark.parametrize(
    ("info", "reason"),
    [
        ((-1, "", "TimeoutExpired: docker info"), "failed with exit code -1"),
        ((0, "not json", ""), "did not return JSON"),
        ((0, "[]", ""), "names no storage directory"),
        ((0, "{}", ""), "names no storage directory"),
        ((0, json.dumps({"DockerRootDir": ""}), ""), "names no storage directory"),
        ((0, json.dumps({"store": None}), ""), "names no storage directory"),
        ((0, json.dumps({"store": {"graphRoot": 7}}), ""), "names no storage directory"),
    ],
)
def test_unknown_storage_path_without_the_image_stops_before_act(host, tmp_path, info, reason):
    host.info = info

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert host.full_runs == []
    assert "cannot measure" in r.note
    assert reason in r.note
    assert "Free up space" not in r.note
    assert "80.0 GB" in r.note
    assert f"docker pull --platform linux/amd64 {w._ACT_RUNNER_IMAGE}" in r.note
    assert f"{w._BYPASS_ENV}=true" in r.note


def test_storage_path_of_a_remote_daemon_is_not_measured(host, tmp_path):
    # Docker Desktop reports a path inside its VM. A parent of that path is a
    # different filesystem, so the check must not fall back to one.
    host.info = (0, json.dumps({"DockerRootDir": str(tmp_path / "vm" / "docker")}), "")

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert host.measured == []
    assert "cannot measure" in r.note


def test_unreadable_filesystem_counts_as_unknown(host, monkeypatch, tmp_path):
    def denied(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(w.shutil, "disk_usage", denied)

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 3
    assert "cannot measure" in r.note


def test_unknown_storage_path_with_the_image_runs_act_without_a_pull(host, tmp_path):
    host.info = (0, "{}", "")
    host.image_rc = 0

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 0
    assert "--pull=false" in host.full_runs[0]
    assert r.stages[-1].detail.startswith("[WARN] cannot measure")


def test_podman_storage_path_is_measured(host, tmp_path):
    # Podman's docker shim has no DockerRootDir field.
    graph = tmp_path / "graph"
    graph.mkdir()
    host.info = (0, json.dumps({"store": {"graphRoot": str(graph)}}), "")

    assert w.run_local_test([WF], tmp_path).exit_code == 0
    assert host.measured == [str(graph)]


@pytest.mark.parametrize(("staging_free", "exit_code"), [(25 * GB - 1, 3), (25 * GB, 0)])
def test_podman_staging_directory_needs_room_for_the_download(
    host, tmp_path, staging_free, exit_code
):
    # Podman stages the download outside its storage, by default in /var/tmp.
    graph, staging = tmp_path / "graph", tmp_path / "staging"
    graph.mkdir()
    staging.mkdir()
    store = {"graphRoot": str(graph), "imageCopyTmpDir": str(staging)}
    host.info = (0, json.dumps({"store": store}), "")
    host.free_at[str(staging)] = staging_free

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == exit_code
    assert (str(staging) in r.note) is (exit_code == 3)


def test_staging_inside_the_storage_root_does_not_lower_its_need(host, tmp_path):
    store = {"graphRoot": str(tmp_path), "imageCopyTmpDir": str(tmp_path)}
    host.info = (0, json.dumps({"store": store}), "")
    host.free = 50 * GB

    assert w.run_local_test([WF], tmp_path).exit_code == 3


@pytest.mark.parametrize("status", ["io.containerd.snapshotter.v1", 1, None])
def test_an_odd_driver_status_is_not_a_containerd_store(host, tmp_path, status):
    info = {"DockerRootDir": str(tmp_path), "DriverStatus": status}
    host.info = (0, json.dumps(info), "")

    assert w.run_local_test([WF], tmp_path).exit_code == 0


@pytest.mark.parametrize(
    ("driver_type", "exit_code"),
    [("io.containerd.snapshotter.v1", 3), ("overlay2", 0)],
)
def test_containerd_image_store_is_measured_when_docker_uses_it(
    host, tmp_path, driver_type, exit_code
):
    # data-root on a large disk does not move the containerd image store.
    w._CONTAINERD_ROOT.mkdir()
    host.free_at[str(w._CONTAINERD_ROOT)] = 50 * GB
    info = {"DockerRootDir": str(tmp_path), "DriverStatus": [["driver-type", driver_type]]}
    host.info = (0, json.dumps(info), "")

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == exit_code
    assert len(host.full_runs) == (1 if exit_code == 0 else 0)


def test_a_workflow_with_no_job_for_act_needs_no_space(host, tmp_path):
    (tmp_path / WF).write_text(
        "on: push\njobs:\n  a:\n    runs-on: windows-latest\n    steps:\n      - run: 'true'\n",
        encoding="utf-8",
    )
    host.free = 0

    r = w.run_local_test([WF], tmp_path)

    assert r.exit_code == 0
    assert host.commands == []


def test_no_full_does_not_check_space(host, tmp_path):
    host.free = 0

    r = w.run_local_test([WF], tmp_path, full=False)

    assert r.exit_code == 0
    assert host.commands == []


def test_bypass_does_not_check_space(host, monkeypatch, tmp_path):
    monkeypatch.setenv(w._BYPASS_ENV, "true")
    host.free = 0

    r = w.run_local_test([WF], tmp_path)

    assert r.bypassed is True
    assert host.commands == []


def test_cli_prints_the_reason_and_exits_3(host, capsys, tmp_path):
    host.free = 50 * GB

    code = w.main(["--repo-root", str(tmp_path), "--files", WF])

    assert code == 3
    assert "50.0 GB free" in capsys.readouterr().out
