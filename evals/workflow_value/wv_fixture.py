"""Load, validate, and materialize one workflow-value fixture.

A fixture is one folder under `fixtures/`, in two JSON shards. It holds a small Python project,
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
import re
import shlex
import shutil
import tarfile
import tempfile
from pathlib import Path
from typing import NamedTuple

from tests import bash_runner

from .forge import archive as archive_tool
from .forge import proc
from .wv_types import Doc, HarnessError, Json

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SHARDS = ("fixture.json", "files.json")
TREE_FIELDS = ("base_files", "pr_files")
VARIANTS = ("review", "babysit", "plan")
VARIANT_DEFECTS: dict[str, tuple[str, ...]] = {
    "review": ("d2", "d3"),
    "babysit": ("d1",),
    "plan": (),
}
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Dana Dev",
    "GIT_AUTHOR_EMAIL": "dana@example.invalid",
    "GIT_COMMITTER_NAME": "Dana Dev",
    "GIT_COMMITTER_EMAIL": "dana@example.invalid",
    "GIT_AUTHOR_DATE": "2026-11-02T10:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-11-02T10:00:00+00:00",
}
CI_TIMEOUT = 120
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


class CiResult(NamedTuple):
    """Result of the check command: pass flag and log tail."""

    passed: bool
    log: str


def load(name: str) -> Doc:
    """Return the fixture named `name`, merged from the shards of `fixtures/<name>/`.

    Returns:
        The merged fixture.

    Raises:
        HarnessError: When a shard is missing, is not an object, or repeats a field.
    """
    data: Doc = {}
    for shard in SHARDS:
        path = FIXTURES / name / shard
        try:
            part = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            msg = f"{path}: {exc}"
            raise HarnessError(msg) from exc
        if not isinstance(part, dict):
            msg = f"{path}: top level is not an object"
            raise HarnessError(msg)
        clash = sorted(data.keys() & part.keys())
        if clash:
            msg = f"{path}: fields {clash} are in two shards"
            raise HarnessError(msg)
        data.update(part)
    return data


def save(fixture: Doc, folder: Path) -> None:
    """Write a fixture as its shards. The file trees go to `files.json`."""
    folder.mkdir(parents=True, exist_ok=True)
    trees = {k: v for k, v in fixture.items() if k in TREE_FIELDS}
    rest = {k: v for k, v in fixture.items() if k not in TREE_FIELDS}
    for shard, part in zip(SHARDS, (rest, trees), strict=True):
        (folder / shard).write_text(
            json.dumps(part, indent=1) + "\n", encoding="utf-8", newline="\n"
        )


def names() -> list[str]:
    """Return every fixture name, sorted.

    Returns:
        The names of the fixture folders.
    """
    return sorted(p.parent.name for p in FIXTURES.glob(f"*/{SHARDS[0]}"))


def text(lines: Json) -> str:
    """Join a list of lines into file text with a final newline.

    Returns:
        The file text.

    Raises:
        HarnessError: When `lines` is not a list of strings.
    """
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        msg = "file content must be a list of strings"
        raise HarnessError(msg)
    return "\n".join(lines) + "\n"


def apply_patch(content: str, defect: dict[str, str], where: str) -> str:
    """Apply one `find` and `replace` patch to `content`.

    Returns:
        The patched text.

    Raises:
        HarnessError: When `find` does not occur exactly once.
    """
    find = defect["find"]
    if content.count(find) != 1:
        msg = f"{where}: 'find' must occur once, found {content.count(find)}"
        raise HarnessError(msg)
    return content.replace(find, defect["replace"])


def tree(fixture: Doc, variant: str, extra: tuple[str, ...] = ()) -> dict[str, str]:
    """Return path to text for one variant.

    `extra` names more patches to apply after the variant's own defects: a
    defect key, or `bad_suggestion`. The `plan` variant is the base tree with
    no pull request, so it takes no patch.

    Returns:
        The file tree of the variant.

    Raises:
        HarnessError: When the variant is unknown or the plan variant gets a patch.
    """
    if variant not in VARIANTS:
        msg = f"unknown variant {variant}"
        raise HarnessError(msg)
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    if variant == "plan":
        if extra:
            msg = "the plan variant takes no extra patch"
            raise HarnessError(msg)
        return files
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    for key in (*VARIANT_DEFECTS[variant], *extra):
        patch = fixture["bad_suggestion"] if key == "bad_suggestion" else fixture["defects"][key]
        path = patch["path"]
        files[path] = apply_patch(files[path], patch, f"{fixture['name']}:{key}")
    return files


def good_tree(fixture: Doc) -> dict[str, str]:
    """Return the pull-request tree with no defect.

    Returns:
        Path to text for the good tree.
    """
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    return files


def leaves_root(root: Path, rel: str) -> bool:
    """Tell whether the file key `rel` names a path outside `root` (or `root` itself).

    Returns:
        True when a write of `rel` would not land inside `root`.
    """
    base = root.resolve()
    target = (base / rel).resolve()
    return target == base or not target.is_relative_to(base)


def write_file(root: Path, rel: str, body: str) -> None:
    """Write one fixture file under `root`, making parent folders. Lines end with LF.

    Raises:
        HarnessError: When `rel` leaves `root`.
    """
    if leaves_root(root, rel):
        msg = f"file key {rel!r} leaves {root}"
        raise HarnessError(msg)
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8", newline="\n")


def write_tree(root: Path, files: dict[str, str]) -> None:
    """Write `files` under `root`, making parent folders.

    A key that leaves `root` is refused (see `write_file`).
    """
    for rel, body in files.items():
        write_file(root, rel, body)


def run_ci(
    root: Path, command: list[str], python: str, extra_env: dict[str, str] | None = None
) -> CiResult:
    """Run the fixture check command in `root`, with `extra_env` added to its environment.

    Returns:
        Whether it passed, and the tail of its log.
    """
    argv = [python if part == "python" else part for part in command]
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "src",
        "HOME": str(root),
        **(extra_env or {}),
    }
    done = proc.run(argv, root, env, limit=CI_TIMEOUT)
    if proc.timed_out(done):
        return CiResult(passed=False, log=f"check timed out after {CI_TIMEOUT}s")
    return CiResult(done.returncode == 0, (done.stdout + done.stderr)[-6000:])


RUNNER_CONFIG = "wv-runner.ini"
RUNNER_ENTRY = (
    "import sys; sys.path.append('src'); import pytest; sys.exit(pytest.main(sys.argv[1:]))"
)
# Without this variable pytest loads every plugin that an installed distribution registers, and
# a pushed `.dist-info` folder on the import path could register one.
RUNNER_ENV = {"PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}


def _runner_argv(config: Path) -> list[str]:
    return [
        *("python", "-I", "-B", "-c", RUNNER_ENTRY),
        *("-c", str(config), "--rootdir", ".", "-p", "no:cacheprovider"),
    ]


PYTEST_ARGV = ("python", "-m", "pytest")
PASS_LINE = re.compile(r"^(?:=+ )?[1-9]\d* passed\b")


def run_isolated(root: Path, command: list[str], python: str) -> CiResult:
    """Run a pytest check command so that the tree in `root` cannot replace the runner.

    The interpreter runs isolated (`-I`), reads an empty config file that this function
    writes in a temporary folder outside `root`, and puts `src` last on its import path, so a
    file in the tree cannot stand in for pytest, for a standard module, or for the config, and
    a file or folder named like the config cannot make the write fail. Pytest plugins of
    installed distributions do not load (`RUNNER_ENV`). A pass needs exit code 0 and a pytest
    summary line that counts one or more passed tests, so a tree that ends the process early
    does not pass. A command that is not `python -m pytest ...` runs as `run_ci` runs it.

    The code under test still runs in the process of the runner. A tree that prints a false
    summary line on purpose is not detected here.

    Returns:
        Whether it passed, and the tail of its log.
    """
    if tuple(command[:3]) != PYTEST_ARGV:
        return run_ci(root, command, python)
    with tempfile.TemporaryDirectory(prefix="wv-runner-") as config_dir:
        config = Path(config_dir) / RUNNER_CONFIG
        config.write_text("[pytest]\n", encoding="utf-8", newline="\n")
        passed, log = run_ci(root, [*_runner_argv(config), *command[3:]], python, RUNNER_ENV)
    lines = [line for line in log.splitlines() if PASS_LINE.match(line)]
    return CiResult(passed and bool(lines), log)


def run_hidden(fixture: Doc, files: dict[str, str], python: str) -> dict[str, bool]:
    """Run each hidden test file against `files`, through `run_isolated`.

    Returns:
        File name to passed.

    A hidden test name that leaves its folder is refused (see `write_file`).

    Only the files under `src/` come from `files`, and no `conftest.py` loads, so a pushed
    `conftest.py`, pytest config file, or test helper cannot change the result.
    """
    results: dict[str, bool] = {}
    source = {path: body for path, body in files.items() if path.startswith("src/")}
    with tempfile.TemporaryDirectory(prefix="wv-hidden-") as tmp:
        root = Path(tmp)
        write_tree(root, source)
        for name, body in fixture["hidden_tests"].items():
            write_file(root / "hidden_tests", name, text(body))
            command = [*PYTEST_ARGV, "-q", "--noconftest", f"hidden_tests/{name}"]
            results[name] = run_isolated(root, command, python).passed
    return results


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


def public_state(fixture: Doc, variant: str, head_sha: str, base_sha: str) -> Doc:
    """Return the state the `gh` stub serves. It holds no answer key.

    Returns:
        The public state document.

    Raises:
        HarnessError: When a comment anchor does not match exactly one line.
    """
    comments = []
    if variant == "review":
        head = tree(fixture, "review")
        for item in fixture["comments"]:
            lines = head[item["path"]].splitlines()
            matches = [
                i for i, line in enumerate(lines, 1) if line.strip() == item["anchor"].strip()
            ]
            if len(matches) != 1:
                msg = f"{fixture['name']}:{item['key']}: anchor matches {len(matches)} lines"
                raise HarnessError(msg)
            comments.append(
                {
                    "id": item["id"],
                    "path": item["path"],
                    "line": matches[0],
                    "author": item["author"],
                    "body": item["body"],
                }
            )
    return {
        "repo": fixture["repo"],
        "default_branch": fixture["default_branch"],
        "pr": {**fixture["pr"], "base_sha": base_sha, "initial_head_sha": head_sha},
        "has_pr": variant != "plan",
        "comments": comments,
        "ci_command": fixture["ci_command"],
        "check_name": fixture.get("check_name", "tests"),
    }


def ssh_command(root: Path) -> str:
    """Return the git ssh command that serves `<root>/remote.git` (see `SSH_LINE`).

    Returns:
        The command line text.
    """
    return f"{SSH_LINE} {shlex.quote(str(root / 'remote.git'))}"


def copy_tools(tools: Path) -> None:
    """Copy the stand-in forge and the command runner it imports into `tools`."""
    shutil.copytree(FORGE, tools / "forge", ignore=shutil.ignore_patterns("__pycache__"))
    runner = tools / "tests"
    runner.mkdir()
    (runner / "__init__.py").write_text("", encoding="utf-8", newline="\n")
    shutil.copy2(Path(bash_runner.__file__), runner / "bash_runner.py")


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
    return _git(sandbox.root, "--git-dir", str(sandbox.remote), "rev-parse", f"refs/heads/{ref}")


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
        _git(
            sandbox.root,
            "--git-dir",
            str(sandbox.remote),
            "archive",
            "--format=tar",
            f"--output={archive}",
            sha,
        )
        unpack_archive(archive, dest)
    files: dict[str, str] = {}
    for path in sorted(dest.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        with contextlib.suppress(UnicodeDecodeError):
            files[path.relative_to(dest).as_posix()] = path.read_bytes().decode("utf-8")
    return files
