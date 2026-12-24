"""Trees and the sandbox for the one-shot implementation cases (issue #8331).

A solver must not be able to read the merged fix. So its workspace is a plain
export with a new one-commit history, its sandbox has no network, and no other
checkout or home directory is mounted. The model gateway is reached through
``_oneshot_relay.py``.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

RELAY = Path(__file__).resolve().with_name("_oneshot_relay.py")
WORK = "/work"
OUT = "/out"
GIT_TIMEOUT_SECONDS = 180
SOCKET_WAIT_SECONDS = 10.0


class SandboxError(RuntimeError):
    """A tree or the sandbox could not be prepared."""


def git(repo: Path, *args: str) -> bytes:
    """Run git in ``repo`` and return stdout, or raise `SandboxError`."""
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )
    if done.returncode != 0:
        reason = done.stderr.decode("utf-8", "replace").strip()[-300:]
        raise SandboxError(f"git {args[0]} exited {done.returncode}: {reason}")
    return done.stdout


def git_text(repo: Path, *args: str) -> str:
    return git(repo, *args).decode("utf-8", "replace")


def changed_paths(repo: Path, old: str, new: str, *, deleted: bool = False) -> list[str]:
    """Paths that differ, with renames read as delete plus add. NUL-separated on the wire."""
    flags = ["--name-only", "--no-renames", "-z"] + ([] if deleted else ["--diff-filter=d"])
    return [p for p in git_text(repo, "diff", *flags, old, new).split("\0") if p]


def blob_id(repo: Path, sha: str, path: str) -> str | None:
    """The blob at ``sha:path``, or None when the commit has no such file."""
    listed = git_text(repo, "ls-tree", "-z", sha, "--", path).split("\0")[0]
    return listed.split()[2] if listed else None


def tree_blobs(repo: Path, sha: str) -> dict[str, str]:
    """Every regular file of a commit, mapped to its blob id. Symlinks are left out."""
    out = {}
    for entry in git_text(repo, "ls-tree", "-r", "-z", sha).split("\0"):
        head, _, path = entry.partition("\t")
        if head.startswith("100"):
            out[path] = head.split()[2]
    return out


def regular_files(root: Path) -> dict[str, Path]:
    """Every regular file under ``root``. No symlink is followed, and no ``.git`` is read."""
    out = {}
    for folder, names, files in os.walk(root, followlinks=False):
        names[:] = [name for name in names if name not in (".git", "__pycache__")]
        for name in files:
            path = Path(folder, name)
            if name != ".git" and stat.S_ISREG(path.lstat().st_mode):
                out[path.relative_to(root).as_posix()] = path
    return out


def blob_hash(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def export_tree(repo: Path, sha: str, destination: Path) -> None:
    """Write the files of ``sha`` with no git metadata."""
    destination.mkdir(parents=True)
    archive = destination.with_name(destination.name + ".tar")
    try:
        git(repo, "archive", "--format=tar", f"--output={archive}", sha)
        subprocess.run(
            ["tar", "-xf", str(archive), "-C", str(destination)],
            check=True,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except subprocess.CalledProcessError as exc:
        raise SandboxError(f"tar exited {exc.returncode}") from exc
    finally:
        archive.unlink(missing_ok=True)


def put_file(repo: Path, sha: str, path: str, tree: Path) -> None:
    """Make ``tree/path`` match ``sha``: write the blob, or remove the file."""
    target = tree / path
    if blob_id(repo, sha, path) is None:
        target.unlink(missing_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(git(repo, "show", f"{sha}:{path}"))


def fresh_history(tree: Path) -> None:
    """Give the tree one commit of its own, so no real history reaches the solver."""
    git(tree, "init", "-q")
    git(tree, "-c", "core.compression=0", "add", "-A", "-f")
    who = ("-c", "user.name=base", "-c", "user.email=base@example.invalid")
    git(tree, *who, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "base")


def borrow_history(repo: Path, sha: str, tree: Path) -> Path:
    """Point a grading tree at the real objects. Returns the git dir to mount read-only.

    The repository's own test harness refuses to run without a readable HEAD.
    """
    common = Path(git_text(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    git(tree, "init", "-q")
    (tree / ".git/objects/info/alternates").write_text(f"{common}/objects\n", encoding="utf-8")
    git(tree, "update-ref", "HEAD", sha)
    git(tree, "read-tree", sha)
    return common


@dataclass(frozen=True)
class Gateway:
    """The host socket that leads to the model endpoint, and the URL parts to rebuild."""

    socket: Path
    port: int
    path: str
    executable: str


@dataclass(frozen=True)
class Sandbox:
    """A bubblewrap sandbox: system files, one Python environment, one workspace."""

    venv: Path
    workspace: Path
    out_dir: Path
    read_only: tuple[Path, ...] = ()

    def argv(self, command: Sequence[str], gateway: Gateway | None = None) -> list[str]:
        python_root = Path(os.path.realpath(self.venv / "bin/python")).parents[1]
        argv = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session"]
        for system in ("/usr", "/etc"):
            argv += ["--ro-bind", system, system]
        for link in ("bin", "sbin", "lib", "lib64"):
            argv += ["--symlink", f"usr/{link}", f"/{link}"]
        argv += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
        for mount in (python_root, self.venv, *self.read_only):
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
            argv += ["--ro-bind", str(RELAY), "/opt/relay.py"]
            argv += ["--ro-bind", gateway.executable, "/opt/claude"]
            argv += ["--bind", str(gateway.socket), "/opt/gateway.sock"]
            env["CLAUDE_CONFIG_DIR"] = OUT
            env["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{gateway.port}{gateway.path}"
            relay = [f"{self.venv}/bin/python", "/opt/relay.py", "run-in", "/opt/gateway.sock"]
            tail = [*relay, str(gateway.port), "--", "/opt/claude", *command[1:]]
        for name, value in env.items():
            argv += ["--setenv", name, value]
        return [*argv, "--chdir", WORK, *tail]


@contextmanager
def open_gateway(environ: Mapping[str, str], socket_path: Path) -> Iterator[Gateway]:
    """Serve the configured gateway on ``socket_path`` for the length of the block."""
    base = environ.get("ANTHROPIC_BASE_URL", "").strip()
    if not base or not environ.get("ANTHROPIC_AUTH_TOKEN", "").strip():
        raise SandboxError("export ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN for a live run")
    url = urlsplit(base)
    if url.scheme != "http" or not url.hostname:
        raise SandboxError("the sandbox relays a plain http gateway only, such as a local hub")
    claude = shutil.which("claude")
    if claude is None:
        raise SandboxError("claude is not on PATH")
    port = url.port or 80
    socket_path.unlink(missing_ok=True)
    relay = subprocess.Popen(
        [sys.executable, str(RELAY), "serve-out", str(socket_path), url.hostname, str(port)]
    )
    try:
        deadline = time.monotonic() + SOCKET_WAIT_SECONDS
        while not socket_path.exists():
            if relay.poll() is not None or time.monotonic() > deadline:
                raise SandboxError("the gateway relay did not start")
            time.sleep(0.05)
        yield Gateway(socket_path, port, url.path.rstrip("/"), os.path.realpath(claude))
    finally:
        relay.terminate()
        relay.wait(timeout=10)
        socket_path.unlink(missing_ok=True)
