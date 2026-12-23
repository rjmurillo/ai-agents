"""Build the shared, read-only inputs: the test environment and one plugin tree for each commit."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ..workflow_value import wv_arms
from ..workflow_value.forge import proc
from ..workflow_value.wv_types import HarnessError
from .fd_cases import git

SYNC_LIMIT = 900
ENV_FILES = ("pyproject.toml", "uv.lock", ".python-version")


def test_env(repo: Path, commit: str, cache: Path) -> Path:
    """Install the locked development dependencies of `commit`, without the project itself.

    An installed project would put the operator's checkout, which holds the fixes, on the import
    path of every test. So only the dependencies are installed.

    Returns:
        The folder of the virtual environment.

    Raises:
        HarnessError: When `uv` is missing or the install fails.
    """
    home = cache / "env" / commit
    done = home / "complete"
    venv = home / "venv"
    if done.is_file():
        return venv
    if shutil.which("uv") is None:
        msg = "`uv` is not on PATH; it builds the test environment"
        raise HarnessError(msg)
    home.mkdir(parents=True, exist_ok=True)
    held = set(git(repo, "ls-tree", "--name-only", commit, "--", *ENV_FILES).split())
    for name in ENV_FILES:
        if name in held:
            (home / name).write_text(git(repo, "show", f"{commit}:{name}"), encoding="utf-8")
    env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(venv)}
    argv = ["uv", "sync", "--frozen", "--no-install-project", "-q", "--project", str(home)]
    result = proc.run(argv, home, env, limit=SYNC_LIMIT)
    if result.returncode != 0:
        msg = f"uv sync: exit {result.returncode}: {result.stderr.strip()[-300:]}"
        raise HarnessError(msg)
    done.touch()
    return venv


def build(repo: Path, commit: str, env_commit: str, cache: Path) -> wv_arms.Assets:
    """Return the plugin tree of `commit` with the test environment of the corpus.

    Returns:
        The assets that a run and a grade share.
    """
    venv = test_env(repo, env_commit, cache)
    assets = wv_arms.build_assets(repo, commit, cache, with_lean=False)
    return assets._replace(python=str(venv / "bin" / "python"), venv_bin=venv / "bin")


def binds(assets: wv_arms.Assets, arm: str) -> list[Path]:
    """Return the paths that a jail must show again below the hidden home.

    A tool outside the home is already visible, and `bwrap` cannot bind over a link there.

    Returns:
        The read-only paths below the home of the caller.
    """
    home = Path.home()
    return [path for path in wv_arms.jail_binds(assets, arm) if path.is_relative_to(home)]
