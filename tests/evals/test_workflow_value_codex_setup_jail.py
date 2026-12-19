"""Tests that the Codex toolkit setup steps run in the jail (ledger AS2).

The first tests run everywhere. The last one starts a real bubblewrap jail with a stand-in
step (no `codex`, no model, no provider) and is skipped where `bwrap` cannot start one.

CI skips the real-jail tests: `.github/workflows/pytest.yml` installs no bubblewrap.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from pathlib import Path

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value.forge import proc
from tests.evals.workflow_value_support import unmask_tmp
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

LIMIT = 30
KEY = "tok-secret-setup"


def _bwrap_works() -> bool:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return False
    argv = [bwrap, "--ro-bind", "/", "/", "--unshare-net", "true"]
    return proc.run(argv, Path.cwd(), dict(os.environ), limit=LIMIT).returncode == 0


def _assets(tmp_path: Path) -> arms.Assets:
    return arms.Assets("sha", tmp_path / "export", None, None, sys.executable, tmp_path / "vbin")


def test_setup_env_is_the_launch_env_without_the_provider_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", KEY)
    seen: list[dict[str, str]] = []

    def record(_argv: list[str], **kw: dict[str, str]) -> str:
        seen.append(kw["env"])
        return ""

    monkeypatch.setattr(arms, "_run", record)
    monkeypatch.setattr(arms, "jail_binds", lambda *_a: [])
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/bwrap")
    version = tmp_path / "codex-home/plugins/cache/ai-agents/project-toolkit/1.0.0"
    version.mkdir(parents=True)
    launch = arms.codex_launch(
        arms.RunSpec("toolkit", "m", "low", "P", "ssh"), tmp_path, _assets(tmp_path)
    )
    verify_equal(len(seen), 3)
    for env in seen:
        verify(KEY not in env.values(), "the provider key is in a setup env")
        verify(arms.PROVIDER_KEY_ENV not in env, "the key variable is in a setup env")
        verify_equal(env["CODEX_HOME"], str(tmp_path / "codex-home"))
    verify_equal(launch.env[arms.PROVIDER_KEY_ENV], KEY)


def test_a_base_arm_runs_no_setup_step_and_builds_no_jail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", KEY)
    monkeypatch.setattr(arms, "_run", lambda *_a, **_k: pytest.fail("base runs no setup"))
    monkeypatch.setattr(arms, "jail_binds", lambda *_a: pytest.fail("base builds no setup jail"))
    arms.codex_launch(arms.RunSpec("aa", "m", "low", "P", "ssh"), tmp_path, _assets(tmp_path))


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap cannot start a jail here")
def test_a_real_setup_step_has_no_network_no_key_and_writes_only_the_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unmask_tmp(monkeypatch, tmp_path).mkdir()
    home = tmp_path / "home"
    root = home / "sb"
    (root / "work").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(arms, "jail_binds", lambda *_a: [])
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    # Control: the listener answers a connect from outside the jail, so a refusal inside is real.
    socket.create_connection(("127.0.0.1", port), timeout=3).close()
    script = (
        "import os, socket, sys\n"
        f"print('key' if os.environ.get({arms.PROVIDER_KEY_ENV!r}) else 'nokey')\n"
        "try:\n"
        f"    socket.create_connection(('127.0.0.1', {port}), timeout=3).close()\n"
        "    print('connected')\n"
        "except OSError:\n"
        "    print('refused')\n"
        f"open({os.fspath(root / 'wrote.txt')!r}, 'w').write('x')\n"
        f"open({os.fspath(home / 'escaped.txt')!r}, 'w').write('x')\n"
        "print('ok')\n"
    )
    env = {"HOME": str(root), "PATH": os.environ["PATH"]}
    steps = arms.SetupSteps(env, root, _assets(tmp_path))
    try:
        out = steps.run([sys.executable, "-I", "-c", script])
    finally:
        listener.close()
    verify_equal(out.split(), ["nokey", "refused", "ok"])
    verify_equal((root / "wrote.txt").read_text(encoding="utf-8"), "x")
    verify(not (home / "escaped.txt").exists(), "a write outside the sandbox reached the host")
