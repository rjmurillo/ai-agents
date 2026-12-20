"""Tests for the read-only folders of `wv_arms.jail`.

The argv tests run everywhere. The last test starts a real bubblewrap jail and
is skipped where `bwrap` cannot start one.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value.forge import proc
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

LIMIT = 30
STUB = "print('stub')\n"


def _launch(argv: list[str]) -> arms.Launch:
    return arms.Launch(argv, dict(os.environ), None, None)


def _bwrap_works() -> bool:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return False
    done = proc.run(
        [bwrap, "--ro-bind", "/", "/", "true"], Path.cwd(), dict(os.environ), limit=LIMIT
    )
    return done.returncode == 0


def _sandbox(tmp_path: Path) -> Path:
    root = tmp_path / "sb"
    for name in ("bin/forge", "work", "state"):
        (root / name).mkdir(parents=True)
    (root / "bin" / "forge" / "gh_stub.py").write_text(STUB, encoding="utf-8")
    return root


def test_locked_folders_mount_read_only_after_the_writable_bind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    space = arms.JailSpace(writable=Path("/box"), locked=(Path("/box/bin"), Path("/box/keep")))
    argv = arms.jail_command(["true"], [], space)
    start = argv.index("--bind")
    verify_equal(
        argv[start : start + 9],
        [
            "--bind",
            "/box",
            "/box",
            "--ro-bind",
            "/box/bin",
            "/box/bin",
            "--ro-bind",
            "/box/keep",
            "/box/keep",
        ],
    )


def test_no_locked_folder_adds_no_mount_after_the_writable_bind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    argv = arms.jail_command(["true"], [], arms.JailSpace(writable=Path("/box")))
    start = argv.index("--bind")
    verify_equal(argv[start : start + 4], ["--bind", "/box", "/box", "--new-session"])


def test_jail_locks_the_bin_folder_of_the_sandbox_when_it_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    bare = arms.jail(_launch(["true"]), tmp_path / "none", []).argv
    verify_equal(bare.count("--ro-bind"), arms.jail_command(["true"], []).count("--ro-bind"))
    root = _sandbox(tmp_path)
    argv = arms.jail(_launch(["true"]), root, []).argv
    start = argv.index("--bind")
    verify_equal(argv[start + 3 : start + 6], ["--ro-bind", str(root / "bin"), str(root / "bin")])


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")
def test_a_jailed_run_cannot_change_the_stand_in_forge(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    tries = {
        "forge": "echo changed > bin/forge/gh_stub.py",
        "bin": "echo new > bin/gh2",
        "remove": "rm -f bin/forge/gh_stub.py",
        "work": "echo ok > work/out.txt",
        "state": "echo ok > state/log.jsonl",
    }
    script = "; ".join(
        f"if ({step}); then echo {name}=open; else echo {name}=locked; fi"
        for name, step in tries.items()
    )
    launch = arms.jail(_launch(["sh", "-c", f"cd {root} && {{ {script}; }} 2>/dev/null"]), root, [])
    done = proc.run(launch.argv, root, launch.env, limit=LIMIT)
    verify_equal(done.returncode, 0)
    verify_equal(
        done.stdout.split(),
        ["forge=locked", "bin=locked", "remove=locked", "work=open", "state=locked"],
    )
    verify_equal((root / "bin" / "forge" / "gh_stub.py").read_text(encoding="utf-8"), STUB)
    verify(not (root / "bin" / "gh2").exists(), "a new file appeared in bin")
    verify_equal((root / "work" / "out.txt").read_text(encoding="utf-8"), "ok\n")
