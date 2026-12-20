"""Shared, read-only inputs of the arms: the export, the lean copy, and the check venv.

`build_assets` builds them once per arm commit and reuses a cached copy that is whole.
"""

from __future__ import annotations

import json
import os
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import NamedTuple

from .forge import archive as archive_tool
from .forge import proc
from .wv_types import HarnessError

PLUGIN = "project-toolkit"
SETUP_TIMEOUT = 180
PYTEST_PIN = "pytest==9.2.0"
VERSION_SNIPPET = "import importlib.metadata as m; print(m.version('pytest'))"
EXPORT_PATHS = ("src/claude", "src/codex", ".agents/plugins")


class Assets(NamedTuple):
    """Shared, read-only inputs built once per arm commit."""

    commit: str
    export: Path
    lean_plugin: Path | None
    lean_digest: str | None
    python: str
    venv_bin: Path

    @property
    def claude_plugin(self) -> Path:
        """Return the Claude Code plugin folder of the export.

        Returns:
            The `src/claude` folder under `export`.
        """
        return self.export / "src" / "claude"


def run_setup(argv: list[str], env: dict[str, str] | None = None, cwd: Path | None = None) -> str:
    """Run a setup command and return its output.

    Returns:
        The standard output.

    Raises:
        HarnessError: When the command exits with a non-zero code.
    """
    done = proc.run(argv, cwd or Path.cwd(), env or dict(os.environ), limit=SETUP_TIMEOUT)
    if done.returncode != 0:
        msg = f"{' '.join(argv[:4])}: exit {done.returncode}: {done.stderr.strip()[-300:]}"
        raise HarnessError(msg)
    return done.stdout


def _aside(path: Path) -> None:
    """Rename an untrusted folder to a free `.old-N` name. The rebuild keeps it."""
    count = 1
    while path.with_name(f"{path.name}.old-{count}").exists():
        count += 1
    path.rename(path.with_name(f"{path.name}.old-{count}"))


def _export(repo: Path, sha: str, home: Path) -> Path:
    """Return the export folder of `sha`. Build it in a temp folder, then rename it.

    A folder that lacks one of `EXPORT_PATHS` is moved aside and built again.

    Returns:
        The complete export folder.

    Raises:
        HarnessError: When the archive cannot be extracted.
    """
    export = home / "export"
    if all((export / rel).is_dir() for rel in EXPORT_PATHS):
        return export
    home.mkdir(parents=True, exist_ok=True)
    if export.exists():
        _aside(export)
    with tempfile.TemporaryDirectory(prefix=".export-", dir=home) as tmp:
        staged, archive = Path(tmp) / "export", Path(tmp) / "export.tar"
        staged.mkdir()
        run_setup(["git", "archive", "-o", str(archive), sha, *EXPORT_PATHS], cwd=repo)
        try:
            archive_tool.extract(archive, staged)
        except (tarfile.TarError, OSError) as exc:
            msg = f"export of {sha} failed: {exc}"
            raise HarnessError(msg) from exc
        staged.rename(export)
    return export


def _lean(repo: Path, export: Path, home: Path) -> str:
    """Build the lean copy when it is missing.

    Returns:
        The tree digest of the lean copy.
    """
    lean_dir, summary = home / "lean", home / "lean.json"
    if not (summary.is_file() and (lean_dir / PLUGIN).is_dir()):
        if lean_dir.exists():
            _aside(lean_dir)
        script = repo / "scripts" / "build_lean_plugin.py"
        source = export / "src" / "claude"
        out = run_setup(
            [
                sys.executable,
                str(script),
                "--out",
                str(lean_dir),
                "--source",
                str(source),
                "--json",
            ],
            cwd=repo,
        )
        summary.write_text(out, encoding="utf-8")
    return str(json.loads(summary.read_text(encoding="utf-8"))["plugin_tree_sha256"])


def _pytest_version(python: Path) -> str | None:
    try:
        env = {"PATH": os.defpath, "LANG": "C.UTF-8"}
        return run_setup([str(python), "-I", "-c", VERSION_SNIPPET], env=env).strip()
    except HarnessError:
        return None


def _venv(cache: Path) -> Path:
    """Return the shared venv. Install `PYTEST_PIN` when another version is there.

    Returns:
        The venv folder.

    Raises:
        HarnessError: When the venv still lacks the pinned pytest after the install.
    """
    venv = cache / "venv"
    python = venv / "bin" / "python"
    if not python.is_file():
        run_setup(["uv", "venv", "-q", str(venv)])
    want = PYTEST_PIN.partition("==")[2]
    if _pytest_version(python) != want:
        run_setup(["uv", "pip", "install", "-q", "--python", str(python), PYTEST_PIN])
    got = _pytest_version(python)
    if got != want:
        msg = f"the venv holds pytest {got}, the pin is {want}"
        raise HarnessError(msg)
    return venv


def build_assets(
    repo: Path, commit: str, cache: Path, *, with_lean: bool = True, lean_digest: str | None = None
) -> Assets:
    """Export the plugin trees at `commit` and build the lean copy. Idempotent.

    A cached export, lean copy, or venv is used when whole. Otherwise it is built again.

    Returns:
        The assets of the commit.

    Raises:
        HarnessError: When `lean_digest` is given and the lean build has another digest.
    """
    sha = run_setup(["git", "rev-parse", f"{commit}^{{commit}}"], cwd=repo).strip()
    home = cache / "arms" / sha
    export = _export(repo, sha, home)
    digest = _lean(repo, export, home) if with_lean else None
    if with_lean and lean_digest is not None and digest != lean_digest:
        msg = f"the lean build has digest {digest}, the pinned digest is {lean_digest}"
        raise HarnessError(msg)
    venv = _venv(cache)
    return Assets(
        commit=sha,
        export=export,
        lean_plugin=home / "lean" / PLUGIN if with_lean else None,
        lean_digest=digest,
        python=str(venv / "bin" / "python"),
        venv_bin=venv / "bin",
    )
