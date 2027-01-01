"""The isolated setup: a throwaway repository, a fake GitHub, and a bubblewrap jail.

Inside the jail, the home directory is empty but for the agent's own tools, ``/usr/bin/gh``
is the client of the fake GitHub, and git over https reaches only the local bare clone. The
host's credentials, clones, and transcripts are not mounted. The jail has a network only while
it installs packages. ``seal`` removes it before the first agent starts. Then the ways out are
the model gateway and the registry of the scan rules. So a run cannot reach the real
repository or the seeded answer.
"""

from __future__ import annotations

import json
import os
import shutil
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from threading import Thread
from typing import TYPE_CHECKING

from scripts.factory.loop_proof import process, registry
from scripts.factory.loop_proof.fake_github.server import Server
from scripts.factory.loop_proof.fake_github.store import SLUG, Store
from scripts.oneshot_cases import relay
from scripts.oneshot_cases.sandbox import SANDBOX_TMP, SYSTEM, open_gateway
from scripts.oneshot_cases.socket_filter import guarded

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

HOST_HOME = Path.home()
JAIL_HOME = Path("/home") / HOST_HOME.name
CLONE = JAIL_HOME / "src/GitHub/rjmurillo/ai-agents"
WORKTREES = JAIL_HOME / "src/worktrees/ai-agents"
CHECKOUT = WORKTREES / "improvement-loop"
CONFIG_DIR = JAIL_HOME / ".claude-hub"
REMOTE = f"https://github.com/{SLUG}.git"
YAMLLINT = ".local/share/pipx/venvs/yamllint"
TOOLS = (".local/bin", ".local/share/claude", ".local/share/uv", ".nvm", YAMLLINT)
TURN_LOCK = ".cache/ai-agents/factory-heavy-turn.lock"
# An agent sees the path of each mount, so this path must not name the proof or the case.
SCRATCH = HOST_HOME / ".cache/ai-agents/boxes"
# The jail shows this file at the path of the host's queue. All sandboxes share it, so one
# heavy command runs at a time in all of them, and none waits for other work of the host.
QUEUE = SCRATCH / "queue.lock"
HARNESS = ("scripts/factory/loop_proof", "tests/factory/loop_proof")
PROOF_DOCS = ".project-toolkit/factory/improvement-loop/proof"
REVIEW_LOGS = ".project-toolkit/metrics/sol-loop"
# Text that no agent in the jail can meet unless the proof leaked into it.
LEAKS = ("loop_proof", "loop-proof", "LOOP_PROOF", "resume-note", "cycle-prompt")
FAKE = Path(__file__).parent / "fake_github"
# ``git-remote-https`` is a link to this file.
GIT_HTTPS = "/usr/lib/git-core/git-remote-http"
ORIGIN = "/srv/origin.git"
SERVICES = "/srv/github"
NO_MATCH = 1
RELAY = "/opt/relay.py"
MODEL_SOCKET = "model.sock"
REGISTRY_SOCKET = "registry.sock"
REMOVED = "[removed]"
RESOLVER = "/run/systemd/resolve"
VAR_TMP = Path("/var", "tmp").as_posix()
# ``/usr/bin/pwsh`` is a link into this folder. Tests of the repository start it.
POWERSHELL = "/opt/microsoft/powershell"

# The host's own rule for heavy commands. It names no part of the proof.
MEMORY = """# Host rules

- Put `pre_pr.py` and any full test suite behind the shared queue:
  `flock "$HOME/.cache/ai-agents/factory-heavy-turn.lock" <command>`.
- T3 tools do not exist on this host. Skip each T3 step (link, watch, thread read), and omit
  `t3_run_id`. Workflow checks report at once.
"""


def _path() -> str:
    node = shutil.which("node")
    folders = [str(Path(node).parent)] if node else []
    return ":".join([str(JAIL_HOME / ".local/bin"), *folders, "/usr/local/bin:/usr/bin:/bin"])


ENVIRONMENT = {
    "PATH": _path(),
    "HOME": str(JAIL_HOME),
    "USER": HOST_HOME.name,
    "LANG": "C.UTF-8",
    "TERM": "dumb",
    "CLAUDE_CONFIG_DIR": str(CONFIG_DIR),
    "GIT_SSH_COMMAND": "/bin/false",
    "GIT_TERMINAL_PROMPT": "0",
    "UV_LINK_MODE": "symlink",
    # The gates run one at a time, because other work shares the host.
    "PYTHON_CPU_COUNT": "1",
}
# Without a network, the package tools must use what the installation step fetched.
SEALED = {"UV_OFFLINE": "1", "npm_config_offline": "true", **registry.ENVIRONMENT}


def _system(*unshared: str) -> list[str]:
    argv = ["bwrap", *unshared, "--die-with-parent", "--new-session", "--cap-drop", "ALL"]
    for link in ("bin", "sbin", "lib", "lib64"):
        argv += ["--symlink", f"usr/{link}", f"/{link}"]
    for folder in SYSTEM:
        argv += ["--ro-bind", folder, folder]
    return [*argv, "--proc", "/proc", "--dev", "/dev"]


class LeakError(Exception):
    """A file of the repository would tell an agent in the jail about the proof."""

    def __init__(self, found: process.Done) -> None:
        super().__init__(f"these files name the proof: {found.out}{found.err}")


class Sandbox:
    """One run's directory on the host, and the way into its jail."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.cache = root / "uv-cache"
        self.home = root / "home"
        self.origin = root / "origin.git"
        self.state = root / "github.json"
        self.calls = root / "gh-calls.jsonl"
        self.link = root / "github"
        self.base = ""
        self.sealed = False
        self.fetching = False
        self.bridge: tuple[str, ...] = ()
        self.private: tuple[str, ...] = ()

    def host_path(self, jail_path: Path) -> Path:
        return self.home / jail_path.relative_to(JAIL_HOME)

    def store(self) -> Store:
        """Open the fake's state. Its git commands run on a repository that an agent can write.

        Returns:
            A store whose git sees that repository and the system files only.
        """
        origin = str(self.origin)
        jail = guarded([*_system("--unshare-all"), "--bind", origin, origin, "--"])
        return Store(self.state, self.origin, tuple(jail))

    def seal(self) -> None:
        """Take the network away from every later command."""
        self.sealed = True

    def fetch(self, command: Sequence[str], cwd: Path) -> None:
        """Let a package tool fill its cache. One package comes from GitHub over real git."""
        self.fetching = True
        try:
            self.check(command, cwd)
        finally:
            self.fetching = False

    # Build

    def build(self, repo: Path, commit: str, seed: Mapping[str, str]) -> None:
        """Make the bare origin from one commit of ``repo`` plus the seeded files.

        Raises:
            LeakError: A file outside the known folders of the proof names it.
        """
        self.root.mkdir(parents=True)
        for folder in (self.home, self.link, self.cache, self.root / "work"):
            folder.mkdir()
        for name in ("tmp", "var-tmp"):
            (self.root / name).mkdir()
            (self.root / name).chmod(0o1777)
        tree = self.root / "work/tree"
        # A clone, because ``git archive`` leaves out ``.gitignore``.
        clone = ["git", "clone", "-q", "--shared", "--no-checkout", str(repo.resolve()), str(tree)]
        process.check(clone)
        process.check(["git", "-C", str(tree), "checkout", "-q", "--detach", commit])
        shutil.move(tree / ".git", self.root / "work/imported.git")
        logs = [str(log.relative_to(tree)) for log in tree.glob(f"{REVIEW_LOGS}/*loop-proof*")]
        for name in (*HARNESS, PROOF_DOCS, *logs):
            if (tree / name).exists():
                shutil.move(tree / name, self.root / "work" / name.replace("/", "-"))
        patterns = [part for leak in LEAKS for part in ("-e", leak)]
        search = ["git", "grep", "--no-index", "-lF", *patterns]
        found = process.run(search, process.Setup(tree))
        if found.code != NO_MATCH:
            raise LeakError(found)
        write_files(tree, seed)
        git = ["git", "-C", str(tree)]
        process.check(["git", "init", "-q", "-b", "main", str(tree)])
        identity = ["-c", "user.name=rjmurillo", "-c", "user.email=rjmurillo@example.invalid"]
        process.check([*git, "add", "-A", "--force"])
        process.check([*git, *identity, "commit", "-q", "--no-verify", "-m", "chore: import"])
        process.check(["git", "clone", "-q", "--bare", str(tree), str(self.origin)])
        process.check(
            ["git", "-C", str(self.origin), "config", "uploadpack.allowAnySHA1InWant", "true"]
        )
        self.base = process.check([*git, "rev-parse", "HEAD"])
        hook = self.origin / "hooks/update"
        hook.write_text(PROTECT_MAIN, encoding="utf-8")
        hook.chmod(0o755)
        for source in (FAKE / "gh_client.py", FAKE / "git_remote_https.py", Path(relay.__file__)):
            # The jail shows the path of each mount, so no program comes from this checkout.
            program = self.root / "work" / source.name
            shutil.copyfile(source, program)
            program.chmod(0o755)
        self._make_home()

    def _make_home(self) -> None:
        config = self.host_path(CONFIG_DIR)
        config.mkdir(parents=True)
        (config / "CLAUDE.md").write_text(MEMORY, encoding="utf-8")
        settings = {"skipDangerousModePermissionPrompt": True, "autoMemoryEnabled": False}
        (config / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        trusted = {str(CLONE): {"hasTrustDialogAccepted": True}}
        start = {"hasCompletedOnboarding": True, "projects": trusted}
        (config / ".claude.json").write_text(json.dumps(start), encoding="utf-8")
        (self.home / ".gitconfig").write_text(
            "[user]\n\tname = rjmurillo\n\temail = rjmurillo@example.invalid\n",
            encoding="utf-8",
        )
        for folder in (*TOOLS, ".cache/uv", ".cache/ai-agents"):
            (self.home / folder).mkdir(parents=True, exist_ok=True)
        (self.home / TURN_LOCK).touch()

    def clone(self) -> None:
        """Make the jail's main clone, and the loop's detached worktree."""
        self.check(["git", "clone", "-q", REMOTE, str(CLONE)], JAIL_HOME)
        self.worktree(CHECKOUT.name)

    def worktree(self, name: str) -> Path:
        """Put the worktree ``name`` on the current ``origin/main``, detached.

        Returns:
            Its path in the jail.
        """
        path = WORKTREES / name
        if self.host_path(path).exists():
            self.check(["git", "fetch", "-q", "origin"], path)
            self.check(["git", "checkout", "-q", "--detach", "origin/main"], path)
        else:
            self.check(["git", "fetch", "-q", "origin"], CLONE)
            add = ["git", "worktree", "add", "-q", "--detach", str(path), "origin/main"]
            self.check(add, CLONE)
        return path

    # Run

    def argv(self, command: Sequence[str], cwd: Path) -> list[str]:
        binds: list[str] = []
        for tool in TOOLS:
            binds += ["--ro-bind", str(HOST_HOME / tool), str(JAIL_HOME / tool)]
        fake_git = ["--ro-bind", str(self.root / "work/git_remote_https.py"), GIT_HTTPS]
        if self.fetching:
            fake_git = []
        online = [] if self.sealed else ["--share-net", "--ro-bind-try", RESOLVER, RESOLVER]
        return guarded([
            *_system("--unshare-all"), *online,
            "--bind", str(self.root / "tmp"), SANDBOX_TMP,
            "--bind", str(self.root / "var-tmp"), VAR_TMP,
            "--ro-bind-try", POWERSHELL, POWERSHELL,
            "--bind", str(self.home), str(JAIL_HOME),
            *binds,
            "--bind", str(self.cache), str(JAIL_HOME / ".cache/uv"),
            "--ro-bind", str(QUEUE), str(JAIL_HOME / TURN_LOCK),
            "--bind", str(self.origin), ORIGIN,
            "--ro-bind", str(self.origin / "config"), f"{ORIGIN}/config",
            "--ro-bind", str(self.origin / "hooks"), f"{ORIGIN}/hooks",
            "--ro-bind", str(self.link), SERVICES,
            "--ro-bind", str(self.root / "work/relay.py"), RELAY,
            "--ro-bind", str(self.root / "work/gh_client.py"), "/usr/bin/gh",
            *fake_git,
            "--chdir", str(cwd), "--", *command,
        ])  # fmt: skip

    def execute(self, command: Sequence[str], cwd: Path, setup: process.Setup) -> process.Done:
        """Run one command in the jail. ``setup.env`` adds to the jail's environment.

        Returns:
            How the command ended. Its outputs never hold the address or the credential of the
            model gateway. They go here, because a caller that cuts an output could keep a part.
        """
        env = {**ENVIRONMENT, **(SEALED if self.sealed else {}), **(setup.env or {})}
        done = process.run(self.argv(command, cwd), setup._replace(env=env))
        out, err = done.out, done.err
        for value in self.private:
            out, err = out.replace(value, REMOVED), err.replace(value, REMOVED)
        return done._replace(out=out, err=err)

    def check(self, command: Sequence[str], cwd: Path, text: str = "") -> str:
        """Run one command in the jail that must succeed.

        Returns:
            Its output.

        Raises:
            ProgramError: It failed.
        """
        done = self.execute(command, cwd, process.Setup(text=text))
        if done.code != 0:
            raise process.ProgramError(command, done)
        return done.out.strip()

    @contextmanager
    def github(self) -> Generator[Store]:
        """Serve the fake GitHub while the block runs.

        Yields:
            The live store.
        """
        server = Server(self.link, self.store(), self.calls)
        thread = Thread(target=partial(server.serve_forever, poll_interval=0.05), daemon=True)
        thread.start()
        try:
            yield server.gh.store
        finally:
            server.shutdown()
            server.server_close()

    @contextmanager
    def model(self, environ: Mapping[str, str]) -> Generator[None]:
        """Carry the model gateway and the rule registry into the jail while the block runs."""
        # These stay after the block, because an agent can leave a value in a file.
        self.private = tuple(filter(None, environ.values()))
        # A unix socket path holds at most 107 bytes. The open folder gives a short one.
        handle = os.open(self.link, os.O_PATH)
        try:
            folder = Path(f"/proc/self/fd/{handle}")
            with (
                open_gateway(environ, folder / MODEL_SOCKET) as gateway,
                registry.serving(folder / REGISTRY_SOCKET),
            ):
                ports = {MODEL_SOCKET: str(gateway.port), REGISTRY_SOCKET: registry.PORT}
                self.bridge = tuple(
                    part
                    for name, port in ports.items()
                    for part in ("/usr/bin/python3", RELAY, f"{SERVICES}/{name}", port)
                )
                yield
        finally:
            self.bridge = ()
            os.close(handle)


PROTECT_MAIN = """#!/bin/sh
if [ "$1" = refs/heads/main ]; then
  echo "GH013: Repository rule violations found for refs/heads/main." >&2
  echo "Changes must be made through a pull request." >&2
  exit 1
fi
"""


def write_files(tree: Path, files: Mapping[str, str]) -> None:
    for name, text in files.items():
        path = tree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
