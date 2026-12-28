"""Trees and the sandbox for the one-shot implementation cases (issue #8331).

A solver must not be able to read the merged fix. So its workspace is a plain
export with a new one-commit history, its sandbox has no network, and no other
checkout or home directory is mounted. The model gateway is reached through
``relay.py``.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from functools import partial
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from scripts.oneshot_cases import relay
from scripts.oneshot_cases.socket_filter import guarded

run_process = import_module("_durable_process").run_process

REPO_ROOT = Path(__file__).resolve().parents[2]
WORK = "/work"
OUT = "/out"
SANDBOX_TMP = Path("/", "tmp").as_posix()
SYSTEM = ("/usr", "/etc")
SKIPPED_FOLDERS = frozenset({".git", "__pycache__"})
GIT_TIMEOUT_SECONDS = 180
ERROR_CHARS = 300
LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


class SandboxError(RuntimeError):
    """A tree or the sandbox could not be prepared."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


def run_tool(command: Sequence[str], folder: Path) -> str:
    """Git finds the repository from ``folder``, not from a caller's ``GIT_DIR``.

    Returns:
        The stdout of a host command.

    Raises:
        SandboxError: The command failed or did not finish.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    # A Ctrl+C in a terminal goes to the whole session, and it would stop git halfway.
    runner = partial(subprocess.run, start_new_session=True)
    code, stdout, stderr, detail = run_process(
        command, folder, env, runner=runner, timeout=GIT_TIMEOUT_SECONDS
    )
    if code != 0:
        reason = detail or stderr.strip()[-ERROR_CHARS:]
        message = f"{' '.join(command[:4])} exited {code}: {reason}"
        raise SandboxError(message)
    return str(stdout)


def git(repo: Path, *args: str) -> str:
    """
    Returns:
        The stdout of a git command in ``repo``.
    """
    return run_tool(["git", *args], repo)


def changed_paths(repo: Path, old: str, new: str, *, deleted: bool = False) -> list[str]:
    """
    Returns:
        The paths that differ. A rename reads as one deletion and one addition.
    """
    flags = ["--name-only", "--no-renames", "-z"] + ([] if deleted else ["--diff-filter=d"])
    return [path for path in git(repo, "diff", *flags, old, new).split("\0") if path]


def blob_id(repo: Path, sha: str, path: str) -> str | None:
    """
    Returns:
        The blob at ``sha:path``, or None when the commit has no such file.
    """
    head, _, _ = git(repo, "ls-tree", "-z", sha, "--", path).partition("\t")
    return head.rsplit(" ", 1)[1] if head else None


def regular_files(root: Path) -> dict[str, Path]:
    """No symlink is followed, and no ``.git`` is read.

    Returns:
        Every regular file under ``root``.
    """
    tops = [top for top in root.iterdir() if top.name != ".git" and not top.is_symlink()]
    found = [path for top in tops for path in (top, *top.rglob("*"))]
    named = {path.relative_to(root): path for path in found if stat.S_ISREG(path.lstat().st_mode)}
    return {
        name.as_posix(): path
        for name, path in named.items()
        if SKIPPED_FOLDERS.isdisjoint(name.parts)
    }


def unpack(repo: Path, sha: str, paths: Sequence[str], destination: Path) -> None:
    """Write files of a commit into a folder, byte for byte. No path means every file."""
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        archive = f"{folder}/files.tar"
        git(repo, "archive", "--format=tar", f"--output={archive}", sha, "--", *paths)
        flags = ["--keep-directory-symlink", "-C", str(destination)]
        run_tool(["tar", "-xf", archive, *flags], destination)


def export_tree(repo: Path, sha: str, destination: Path) -> None:
    """Write the files of ``sha`` with no git metadata."""
    destination.mkdir(parents=True)
    unpack(repo, sha, (), destination)


def inside(tree: Path, path: str) -> Path:
    """
    Returns:
        The place of a path in a tree.

    Raises:
        SandboxError: A symlink of the tree leads the path out of it.
    """
    target = tree / path
    if not target.parent.resolve().is_relative_to(tree.resolve()):
        detail = f"{path} leaves the tree through a symlink"
        raise SandboxError(detail)
    return target


def put_files(repo: Path, sha: str, paths: Sequence[str], tree: Path) -> None:
    """Make each path in the tree match ``sha``: write the file, or remove it."""
    present = [path for path in paths if blob_id(repo, sha, path) is not None]
    for path in paths:
        inside(tree, path).unlink(missing_ok=True)
    if present:
        unpack(repo, sha, [f":(literal){path}" for path in present], tree)


def fresh_history(tree: Path) -> None:
    """Give the tree one commit of its own, so no real history reaches the solver."""
    git(tree, "init", "-q")
    git(tree, "-c", "core.compression=0", "add", "-A", "-f")
    who = ("-c", "user.name=base", "-c", "user.email=base@example.invalid")
    git(tree, *who, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "base")


def borrow_history(repo: Path, sha: str, tree: Path) -> Path:
    """The repository's own test harness refuses to run without a readable HEAD.

    Returns:
        The object store to mount read-only, after the tree borrows it. The rest of
        the git dir stays out: its config can hold a credential.
    """
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    objects = Path(common) / "objects"
    git(tree, "init", "-q")
    (tree / ".git/objects/info/alternates").write_text(f"{objects}\n", encoding="utf-8")
    git(tree, "update-ref", "HEAD", sha)
    git(tree, "read-tree", sha)
    return objects


def python_root(venv: Path) -> Path:
    """
    Returns:
        The installation behind a virtual environment, which the sandbox mounts too.

    Raises:
        SandboxError: A mount would hold the home directory or this checkout, whose
            history has the answers.
    """
    root = (venv / "bin/python").resolve().parents[1]
    private = {"the home directory": Path.home().resolve(), "this checkout": REPO_ROOT}
    for held in (*SYSTEM, root, venv):
        for name, path in private.items():
            if path.is_relative_to(Path(held).resolve()):
                detail = f"the sandbox would mount {held}, which holds {name}"
                raise SandboxError(detail)
    return root


class Gateway(NamedTuple):
    """The host socket that leads to the model endpoint, and the URL parts to rebuild."""

    socket: Path
    port: int
    path: str
    executable: str


class Sandbox(NamedTuple):
    """A bubblewrap sandbox: system files, one Python environment, one workspace."""

    venv: Path
    workspace: Path
    out_dir: Path
    read_only: tuple[Path, ...] = ()

    def argv(self, command: Sequence[str], gateway: Gateway | None = None) -> list[str]:
        """
        Returns:
            The command line that runs ``command`` inside the sandbox.

        Raises:
            SandboxError: There is no socket filter for this machine type.
        """
        argv = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session"]
        argv += ["--unshare-user", "--disable-userns", "--cap-drop", "ALL"]
        for link in ("bin", "sbin", "lib", "lib64"):
            argv += ["--symlink", f"usr/{link}", f"/{link}"]
        argv += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", SANDBOX_TMP]
        for mount in (*SYSTEM, python_root(self.venv), self.venv, *self.read_only):
            argv += ["--ro-bind", str(mount), str(mount)]
        argv += ["--bind", str(self.workspace), WORK, "--bind", str(self.out_dir), OUT]
        env = {
            "HOME": OUT,
            "LANG": "C.UTF-8",
            "PATH": f"{self.venv}/bin:/usr/bin:/bin",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        tail = list(command)
        if gateway is not None:
            argv += ["--ro-bind", relay.__file__, "/opt/relay.py"]
            argv += ["--ro-bind", gateway.executable, "/opt/claude"]
            argv += ["--bind", str(gateway.socket), "/opt/gateway.sock"]
            env["CLAUDE_CONFIG_DIR"] = OUT
            env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{gateway.port}{gateway.path}"
            bridge = [f"{self.venv}/bin/python", "/opt/relay.py", "/opt/gateway.sock"]
            tail = [*bridge, str(gateway.port), "/opt/claude", *command[1:]]
        for name, value in env.items():
            argv += ["--setenv", name, value]
        try:
            return guarded([*argv, "--chdir", WORK, *tail])
        except ValueError as exc:
            raise SandboxError(str(exc)) from exc


def read_gateway(environ: Mapping[str, str], socket_path: Path) -> tuple[Gateway, str]:
    """
    Returns:
        The configured gateway and its loopback address.

    Raises:
        SandboxError: The environment names no gateway that the sandbox can relay.
    """
    url = urlsplit(environ.get("ANTHROPIC_BASE_URL", "").strip())
    claude = shutil.which("claude")
    problem = None
    if not url.scheme or not environ.get("ANTHROPIC_AUTH_TOKEN", "").strip():
        problem = "export ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN for a live run"
    elif url.scheme != "http" or not url.hostname:
        problem = "the sandbox relays a plain http gateway only, such as a local hub"
    elif url.hostname not in LOOPBACK:
        problem = "plain http would show the token to the network: use a gateway on this machine"
    elif claude is None:
        problem = "claude is not on PATH"
    if problem:
        raise SandboxError(problem)
    executable = str(Path(claude or "").resolve())
    # A resolver may map the name to another machine, so the address is fixed here.
    host = "127.0.0.1" if url.hostname == "localhost" else str(url.hostname)
    return Gateway(socket_path, url.port or 80, url.path.rstrip("/"), executable), host


@contextmanager
def open_gateway(environ: Mapping[str, str], socket_path: Path) -> Generator[Gateway]:
    """Serve the configured gateway on ``socket_path`` for the length of the block.

    Yields:
        The gateway to pass to ``Sandbox.argv``.
    """
    gateway, host = read_gateway(environ, socket_path)
    socket_path.unlink(missing_ok=True)
    listener = relay.unix_listener(socket_path)
    try:
        with relay.serving(listener, lambda: relay.tcp_connect(host, gateway.port)):
            yield gateway
    finally:
        socket_path.unlink(missing_ok=True)
