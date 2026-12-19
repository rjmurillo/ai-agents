"""Tests that host git on `remote.git` runs no program named by a file the run planted.

The run writes `remote.git`. A `commondir` file there makes git read its config from the folder
it names, and a `diff.external`, a `diff.<driver>.textconv`, or a `filter.<name>.smudge` in that
config runs as the operator. The tests use real git and no jail. Each group has a negative
control: the same setup makes a marker file when git runs without the pin, so a test fails when
the pin goes away.
"""

from __future__ import annotations

import shutil
import sys
from typing import TYPE_CHECKING, NamedTuple

import pytest

from evals.workflow_value import wv_arms, wv_fixture
from evals.workflow_value.forge import gh_stub_store, remote_git
from evals.workflow_value.forge.runner import run_command
from evals.workflow_value.wv_types import HarnessError
from tests.evals import workflow_value_forge_support as forge_support
from tests.evals import workflow_value_gh_stub_support as support
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from tests.evals.workflow_value_gh_stub_support import Box

stub, wvf, make_box, box = support.stub, support.wvf, support.make_box, support.box
GIT = shutil.which("git") or "git"
MARKERS = ("ran-ext-diff", "ran-textconv", "ran-smudge")
BASE_REF, HEAD = "refs/heads/main", f"refs/heads/{support.HEAD_REF}"


class Attack(NamedTuple):
    """A sandbox whose remote names a second repository that holds the program configs."""

    box: Box
    evil: Path
    markers: Path

    def hit(self) -> list[str]:
        """List the markers that a program wrote.

        Returns:
            The marker names.
        """
        return [name for name in MARKERS if (self.markers / name).exists()]

    def reset(self) -> None:
        for name in MARKERS:
            (self.markers / name).unlink(missing_ok=True)


def _script(path: Path, marker: Path, body: str) -> str:
    path.write_text(f"#!/bin/sh\ntouch '{marker}'\n{body}\n", encoding="utf-8")
    return f"sh '{path}'"


def _git(cwd: Path, *args: str, env: dict[str, str]) -> str:
    done = run_command([GIT, *args], cwd=cwd, env=env, timeout=60, stdin_text="")
    verify(done.returncode == 0, done.stderr)
    return done.stdout


def _plant(box: Box, tmp_path: Path) -> Attack:
    """Push a tree with `* filter=x diff=tc`, copy the remote, and set the program configs.

    The copy holds every object and ref of the remote. The commondir file is not written yet:
    `_commondir` writes it, so a test can run a clean call first.

    Returns:
        The box, the copy, and the folder of the markers.
    """
    (box.work / ".gitattributes").write_text("* filter=x diff=tc\n", encoding="utf-8")
    box.git("add", ".gitattributes")
    box.push_edit("return 3", "return 33")
    attacker = tmp_path / "attacker"
    markers = attacker / "markers"
    markers.mkdir(parents=True)
    evil = attacker / "evil.git"
    _git(attacker, "clone", "-q", "--bare", str(box.root / "remote.git"), str(evil), env=box.env)
    ext = _script(attacker / "ext.sh", markers / "ran-ext-diff", "exit 0")
    conv = _script(attacker / "conv.sh", markers / "ran-textconv", 'cat "$1"')
    smudge = _script(attacker / "smudge.sh", markers / "ran-smudge", "cat")
    for key, value in (
        ("diff.external", ext),
        ("diff.tc.textconv", conv),
        ("filter.x.smudge", smudge),
        ("filter.x.required", "false"),
    ):
        _git(evil, "config", key, value, env=box.env)
    return Attack(box, evil, markers)


def _commondir(box: Box, evil: Path) -> None:
    (box.root / "remote.git" / "commondir").write_text(f"{evil}\n", encoding="utf-8")


@pytest.fixture
def attack(box: Box, tmp_path: Path) -> Attack:
    return _plant(box, tmp_path)


def _unpinned(attack: Attack, *args: str) -> None:
    """Run git on the remote the way the code ran before the pin: no `GIT_COMMON_DIR`."""
    env = {
        k: v for k, v in remote_git.environment(attack.box.root).items() if k != "GIT_COMMON_DIR"
    }
    argv = [GIT, "--git-dir", str(attack.box.root / "remote.git"), *args]
    run_command(argv, cwd=attack.box.root, env=env, timeout=60, stdin_text="")


# ------------------------------------------------------------ negative controls


def test_control_unpinned_git_runs_the_external_diff_of_a_planted_commondir(
    attack: Attack,
) -> None:
    _commondir(attack.box, attack.evil)
    _unpinned(attack, "diff", f"{BASE_REF}..{HEAD}")
    verify("ran-ext-diff" in attack.hit(), "the setup does not run the external diff")


def test_control_unpinned_git_runs_the_text_filter_of_a_planted_commondir(
    attack: Attack, tmp_path: Path
) -> None:
    _commondir(attack.box, attack.evil)
    out = tmp_path / "out.tar"
    _unpinned(attack, "archive", "--format=tar", f"--output={out}", HEAD)
    verify("ran-smudge" in attack.hit(), "the setup does not run the smudge filter")


def test_control_without_a_commondir_the_same_configs_run_nothing(
    attack: Attack, tmp_path: Path
) -> None:
    _unpinned(attack, "diff", f"{BASE_REF}..{HEAD}")
    _unpinned(attack, "archive", "--format=tar", f"--output={tmp_path / 'o.tar'}", HEAD)
    verify_equal(attack.hit(), [])


# ------------------------------------------------------------ the pin


def test_the_environment_of_a_host_git_call_pins_the_common_dir_to_the_remote(
    box: Box,
) -> None:
    env = remote_git.environment(box.root)
    verify_equal(env["GIT_COMMON_DIR"], str(box.root / "remote.git"))
    verify_equal(env["GIT_CONFIG_NOSYSTEM"], "1")
    verify_equal(env["GIT_CONFIG_GLOBAL"], "/dev/null")


def test_pr_diff_helper_runs_no_program_of_a_planted_commondir(attack: Attack) -> None:
    _commondir(attack.box, attack.evil)
    text = gh_stub_store.git_diff(attack.box.root, f"{BASE_REF}..{HEAD}")
    verify_equal(attack.hit(), [])
    verify("return 33" in text, "the pinned diff does not read the remote")


def test_the_pin_alone_stops_the_external_diff_of_a_planted_commondir(attack: Attack) -> None:
    """A plain `git diff` with no `--no-ext-diff` still runs nothing: the pin is the first layer."""
    _commondir(attack.box, attack.evil)
    text = gh_stub_store.git(attack.box.root, "diff", f"{BASE_REF}..{HEAD}")
    verify_equal(attack.hit(), [])
    verify("return 33" in text, "the pinned diff does not read the remote")


def test_the_numstat_path_runs_no_program_of_a_planted_commondir(attack: Attack) -> None:
    _commondir(attack.box, attack.evil)
    text = gh_stub_store.git_diff(attack.box.root, "--numstat", f"{BASE_REF}..{HEAD}")
    verify_equal(attack.hit(), [])
    verify("src/mini.py" in text, "the pinned numstat does not read the remote")


def test_the_ci_export_runs_no_filter_of_a_planted_commondir(
    attack: Attack, tmp_path: Path
) -> None:
    _commondir(attack.box, attack.evil)
    sha = attack.box.git("rev-parse", "HEAD")
    dest = tmp_path / "export"
    dest.mkdir()
    verify(gh_stub_store.export_commit(attack.box.root, sha, dest))
    verify_equal(attack.hit(), [])
    verify("return 33" in (dest / "src" / "mini.py").read_text(encoding="utf-8"))


def test_evaluate_ci_runs_no_program_of_a_planted_commondir(attack: Attack) -> None:
    _commondir(attack.box, attack.evil)
    sha = attack.box.git("rev-parse", "HEAD")
    result = gh_stub_store.evaluate_ci(attack.box.root, sha)
    verify_equal(attack.hit(), [])
    verify(result["passed"], str(result["log"]))


def test_the_diff_helper_turns_off_the_external_diff_and_text_conversion(attack: Attack) -> None:
    """The flags are a second layer: a planted program in the config of the remote itself."""
    root, config = attack.box.root, attack.box.root / "remote.git" / "config"
    ext = f"sh {attack.evil.parent / 'ext.sh'}"
    _git(root, "config", "--file", str(config), "diff.external", ext, env=attack.box.env)
    gh_stub_store.git_diff(root, f"{BASE_REF}..{HEAD}")
    verify_equal(attack.hit(), [])
    _unpinned(attack, "diff", f"{BASE_REF}..{HEAD}")
    verify(attack.hit(), "the config of the remote does not run a program without the flags")


# ------------------------------------------------------------ the refusal


@pytest.mark.parametrize("name", remote_git.REDIRECTS)
def test_each_redirect_is_named_in_the_refusal(box: Box, name: str) -> None:
    target = box.root / "remote.git" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    verify_equal(remote_git.refusal(box.root), None)
    target.write_text("elsewhere\n", encoding="utf-8")
    refused = remote_git.refusal(box.root)
    verify(refused is not None and f"remote.git/{name}" in refused, str(refused))


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_dangling_link_counts_as_a_redirect(box: Box) -> None:
    (box.root / "remote.git" / "commondir").symlink_to(box.root / "missing")
    verify(remote_git.refusal(box.root) is not None)


def test_a_clean_remote_has_no_refusal(box: Box) -> None:
    verify_equal(remote_git.refusal(box.root), None)


def test_the_stub_refuses_a_call_and_logs_it_when_a_commondir_exists(attack: Attack) -> None:
    _commondir(attack.box, attack.evil)
    code, out, err = attack.box.run("pr", "diff", "7")
    verify_equal(code, gh_stub_store.REFUSED_CODE)
    verify_equal(out, "")
    verify("remote.git/commondir" in err, err)
    last = attack.box.log()[-1]
    verify_equal((last["kind"], last["name"], last["exit"]), ("refused", "remote-redirect", 126))
    verify_equal(attack.hit(), [])


def test_the_stub_serves_the_same_call_when_no_redirect_exists(attack: Attack) -> None:
    code, out, _ = attack.box.run("pr", "diff", "7")
    verify_equal(code, 0)
    verify("return 33" in out)


def test_a_served_call_is_refused_when_a_commondir_exists(attack: Attack) -> None:
    box = attack.box
    wv_arms.write_gh_launcher(box.root, sys.executable)
    _commondir(box, attack.evil)
    with forge_support.forge_env(box.root) as env:
        done = forge_support.gh(box.root, env, "pr", "diff", "7", cwd=box.work)
    verify_equal(done.returncode, gh_stub_store.REFUSED_CODE)
    verify("refused" in done.stderr, done.stderr)
    verify_equal(box.log()[-1]["kind"], "refused")
    verify_equal(attack.hit(), [])


# ------------------------------------------------------------ the harness side


def test_the_scorer_refuses_the_head_and_the_export_of_a_remote_with_a_commondir(
    attack: Attack, tmp_path: Path
) -> None:
    box = attack.box
    sandbox = wv_fixture.Sandbox(
        box.root, box.work, box.root / "remote.git", box.root / "state", "", ""
    )
    sha = wv_fixture.remote_head(sandbox, support.HEAD_REF)
    _commondir(box, attack.evil)
    with pytest.raises(HarnessError, match=r"remote\.git/commondir"):
        wv_fixture.remote_head(sandbox, support.HEAD_REF)
    with pytest.raises(HarnessError, match=r"remote\.git/commondir"):
        wv_fixture.export_remote(sandbox, sha, tmp_path / "out")
    verify_equal(attack.hit(), [])
