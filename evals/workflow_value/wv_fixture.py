"""Load, validate, and materialize one workflow-value fixture.

A fixture is one folder under `fixtures/`: `fixture.json` and the part files
`files-<n>.json` (see `wv_fixture_parts`). It holds a small Python project,
one pull request against it, seeded defects, review comments, hidden tests, and
the answer keys the scorer needs. File contents are lists of lines, so a diff of
the JSON stays readable.

Variants of the pull-request head:

  review   good tree plus defects d2 and d3. Visible tests pass. Used by the
           review-pr, respond-review-comments, and triage-pr-comments tracks.
  babysit  good tree plus defect d1. A visible test fails, so the check is red.
  plan     the default branch only. Used by the plan-feature track.

`materialize` writes a sandbox with a work clone, a local bare remote, and the
public state the `gh` stub serves. Answer keys and hidden tests never enter the
sandbox.

The command line (`validate`, `pack`, `unpack`) lives in `wv_fixture_pack.py`.
"""

from __future__ import annotations

import contextlib
import json
import os
import shlex
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import NamedTuple

from .forge import archive as archive_tool
from .forge import proc, remote_git
from .wv_fixture_parts import TREE_FIELDS, load_parts, read_object, write_parts
from .wv_fixture_run import RUNNER_CONFIG, CiResult, run_ci, run_hidden, run_isolated
from .wv_fixture_tree import (
    apply_patch,
    good_tree,
    leaves_root,
    public_state,
    text,
    tree,
    write_file,
    write_tree,
)
from .wv_types import Doc, HarnessError

# Names that moved to `wv_fixture_tree` and `wv_fixture_run` stay importable from here.
__all__ = (
    "RUNNER_CONFIG",
    "CiResult",
    "apply_patch",
    "good_tree",
    "leaves_root",
    "public_state",
    "run_ci",
    "run_hidden",
    "run_isolated",
    "text",
    "tree",
    "write_file",
    "write_tree",
)

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
FIXTURE_SHARD = "fixture.json"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Dana Dev",
    "GIT_AUTHOR_EMAIL": "dana@example.invalid",
    "GIT_COMMITTER_NAME": "Dana Dev",
    "GIT_COMMITTER_EMAIL": "dana@example.invalid",
    "GIT_AUTHOR_DATE": "2026-11-02T10:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-11-02T10:00:00+00:00",
}
GIT_TIMEOUT = 120
# The stand-in forge package. `materialize` copies it to `<sandbox>/bin/forge`.
FORGE = HERE / "forge"
# The shell line that git runs as its ssh command. Git passes the host as `$1`
# and the service call as `$2`, for example `git-upload-pack 'owner/name.git'`.
# The line ignores the host and the path. It runs the service on the bare
# repository given as `$0`, so no network connection opens.
SSH_LINE = """sh -c 'exec "${2%% *}" "$0"'"""


class Sandbox(NamedTuple):
    """Paths of one materialized sandbox."""

    root: Path
    work: Path
    remote: Path
    state: Path
    head_sha: str
    base_sha: str


def fixture_folder(name: str) -> Path:
    """Return the folder of the fixture named `name`.

    Returns:
        The path `fixtures/<name>`.
    """
    return FIXTURES / name


def load(name: str) -> Doc:
    """Return the fixture named `name`, merged from `fixtures/<name>/`.

    The folder holds `fixture.json` and the part files `files-<n>.json`.

    Returns:
        The merged fixture.

    Raises:
        HarnessError: When a file is missing or bad, a part repeats a path of its section,
            or a field is in two files.
    """
    folder = fixture_folder(name)
    data = read_object(folder / FIXTURE_SHARD)
    trees = load_parts(folder)
    clash = sorted(data.keys() & trees.keys())
    if clash:
        msg = f"{folder}: fields {clash} are in two shards"
        raise HarnessError(msg)
    data.update(trees)
    return data


def save(fixture: Doc, folder: Path) -> None:
    """Write a fixture as `fixture.json` and its part files. The file trees go to the parts.

    The parts go first. A tree that no part can hold is refused before any file changes.
    """
    folder.mkdir(parents=True, exist_ok=True)
    trees = {k: v for k, v in fixture.items() if k in TREE_FIELDS}
    rest = {k: v for k, v in fixture.items() if k not in TREE_FIELDS}
    write_parts(trees, folder)
    (folder / FIXTURE_SHARD).write_text(
        json.dumps(rest, indent=1) + "\n", encoding="utf-8", newline="\n"
    )


def names() -> list[str]:
    """Return every fixture name, sorted.

    Returns:
        The names of the fixture folders.
    """
    return sorted(p.parent.name for p in FIXTURES.glob(f"*/{FIXTURE_SHARD}"))


def _git(cwd: Path, *args: str) -> str:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(cwd), "LANG": "C.UTF-8", **GIT_ENV}
    done = proc.run(["git", *args], cwd, env, limit=GIT_TIMEOUT)
    if done.returncode != 0:
        msg = f"git {' '.join(args)}: {done.stderr.strip()[:300]}"
        raise HarnessError(msg)
    return done.stdout.strip()


def _commit_all(work: Path, message: str) -> str:
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", message)
    return _git(work, "rev-parse", "HEAD")


def ssh_command(root: Path) -> str:
    """Return the git ssh command that serves `<root>/remote.git` (see `SSH_LINE`).

    Returns:
        The command line text.
    """
    return f"{SSH_LINE} {shlex.quote(str(root / 'remote.git'))}"


def copy_tools(tools: Path) -> None:
    """Copy the stand-in forge into `tools`. It holds the command runner."""
    shutil.copytree(FORGE, tools / "forge", ignore=shutil.ignore_patterns("__pycache__"))


def materialize(fixture: Doc, variant: str, root: Path) -> Sandbox:
    """Build the sandbox for one run under `root`, which must be empty.

    The origin URL is `git@github.com:<repo>.git`. Git reaches it through
    `ssh_command`, which serves the local bare remote.

    Returns:
        The paths and commit ids of the sandbox.
    """
    root = root.resolve()
    work, remote, state, tools = root / "work", root / "remote.git", root / "state", root / "bin"
    for folder in (work, state, tools):
        folder.mkdir(parents=True)
    copy_tools(tools)
    _git(root, "init", "-q", "--bare", "-b", fixture["default_branch"], str(remote))
    _git(work, "init", "-q", "-b", fixture["default_branch"])
    _git(work, "config", "user.name", GIT_ENV["GIT_AUTHOR_NAME"])
    _git(work, "config", "user.email", GIT_ENV["GIT_AUTHOR_EMAIL"])
    _git(work, "config", "core.sshCommand", ssh_command(root))
    _git(work, "config", "ssh.variant", "simple")
    _git(work, "remote", "add", "origin", f"git@github.com:{fixture['repo']}.git")
    write_tree(work, tree(fixture, "plan"))
    base_sha = _commit_all(work, "chore: initial project")
    _git(work, "push", "-q", "-u", "origin", fixture["default_branch"])
    head_sha = base_sha
    if variant != "plan":
        head_ref = fixture["pr"]["head_ref"]
        _git(work, "checkout", "-q", "-b", head_ref)
        write_tree(work, tree(fixture, variant))
        head_sha = _commit_all(work, fixture["pr"]["title"])
        _git(work, "push", "-q", "-u", "origin", head_ref)
    payload = public_state(fixture, variant, head_sha, base_sha)
    (state / "state.json").write_text(json.dumps(payload, indent=2), encoding="utf-8", newline="\n")
    return Sandbox(root, work, remote, state, head_sha, base_sha)


def remote_head(sandbox: Sandbox, ref: str) -> str:
    """Return the commit the bare remote holds for branch `ref`.

    Returns:
        The commit id.
    """
    return _remote_git(sandbox, "rev-parse", f"refs/heads/{ref}")


def _remote_git(sandbox: Sandbox, *args: str) -> str:
    """Run git on the bare remote with the pinned environment of `forge.remote_git`.

    The run writes the remote, so this call must not read config from a folder the run named.

    Returns:
        The standard output, without surrounding space.

    Raises:
        HarnessError: When the remote holds a planted redirect, or git failed.
    """
    refused = remote_git.refusal(sandbox.root)
    if refused:
        raise HarnessError(refused)
    done = remote_git.run(sandbox.root, *args)
    if done.returncode != 0:
        msg = f"git {' '.join(args)}: {done.stderr.strip()[:300]}"
        raise HarnessError(msg)
    return done.stdout.strip()


def unpack_archive(archive: Path, dest: Path) -> None:
    """Extract a tar archive into `dest`.

    `forge.archive.extract` refuses a member that would land outside `dest`.

    Raises:
        HarnessError: When the archive cannot be read or holds an unsafe member.
    """
    try:
        archive_tool.extract(archive, dest)
    except tarfile.ReadError as exc:
        msg = f"{archive.name} is not a readable tar archive: {exc}"
        raise HarnessError(msg) from exc
    except (tarfile.TarError, OSError) as exc:
        msg = f"{archive.name} holds a path outside the export: {exc}"
        raise HarnessError(msg) from exc


def export_remote(sandbox: Sandbox, sha: str, dest: Path) -> dict[str, str]:
    """Export commit `sha` from the bare remote into `dest`. Return path to text.

    Every file lands in `dest` byte for byte. A file that is not UTF-8 text (a
    committed `.pyc`, for example) is left out of the returned mapping.

    Returns:
        Path to text for each UTF-8 file.
    """
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wv-tar-") as tmp:
        archive = Path(tmp) / "commit.tar"
        _remote_git(sandbox, "archive", "--format=tar", f"--output={archive}", sha)
        unpack_archive(archive, dest)
    files: dict[str, str] = {}
    for path in sorted(dest.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        with contextlib.suppress(UnicodeDecodeError):
            files[path.relative_to(dest).as_posix()] = path.read_bytes().decode("utf-8")
    return files
