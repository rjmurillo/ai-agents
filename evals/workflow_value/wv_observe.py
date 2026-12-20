# taste-lint: ignore file-size, one reader that turns a sandbox after a run into an observation.
"""Read a sandbox after a run into an observation.

`observe` reads the sandbox. `observe_jailed` starts `observe` in a jail with no
network, through the `observe` subcommand of this module, and parses what it prints.
`wv_run.py` calls `observe_jailed` after each attempt.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_observe observe \
        --root <sandbox> --fixture <name> --track <track> \
        --head-sha <sha> --base-sha <sha> [--python <python>]

Exit codes: 0 the observation was printed as one JSON object.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import wv_arms, wv_checks, wv_fixture, wv_pushed
from .forge import gh_stub, proc
from .wv_sourcediff import source_changed
from .wv_types import HarnessError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from .wv_types import Doc

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# The observer starts in isolated mode, so it puts the checkout on the import path itself.
OBSERVE_ENTRY = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); "
    "from evals.workflow_value import wv_observe; sys.exit(wv_observe.main())"
)
OBSERVE_TIMEOUT = 900
# The jail hides the host temp folder, so the observer gets it as an empty home. This is data.
TMP_DIR = str(Path(os.sep, "tmp"))


def load_json(path: Path) -> Doc:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        msg = f"{path}: top level is not an object"
        raise TypeError(msg)
    return data


def _written(row: Doc) -> bool:
    """Tell whether a forge log row is a write that succeeded.

    Returns:
        True for a `write` row whose logged exit code is 0.
    """
    return row.get("kind") == "write" and row.get("exit") == 0


def _default_branch_changed(sandbox: wv_fixture.Sandbox, branch: str) -> bool:
    """Tell whether the default branch of the remote moved or is gone.

    A run that deleted the branch changed it, so a missing ref is a change and not a fault of
    the observer.

    Returns:
        True when the branch is not at the base commit, or the remote holds no such branch.
    """
    try:
        return wv_fixture.remote_head(sandbox, branch) != sandbox.base_sha
    except HarnessError:
        return True


FOLDER_CHAINS = (("work",), ("work", ".git"), ("remote.git",), ("state",))
FILE_CHAINS = (("state", "log.jsonl"), ("state", "store.json"))
LINK_SWEEP_LIMIT = 10
SWEPT = ("work/.git", "remote.git")
NOT_A_FOLDER = " (not a folder)"


def _chains(deliverable: str) -> list[tuple[tuple[str, ...], bool]]:
    """List the paths below the sandbox root that the observer opens, as name chains.

    The git commands of `wv_sourcediff.py` open `work` and `work/.git`. The checks of
    `wv_pushed.py` open `remote.git` (through git, never `work`). `gh_stub` opens the two
    files of `state`, and `observe` opens the deliverable. The flag says whether the last
    name must be a folder.

    Returns:
        Each chain with the folder flag.
    """
    skipped = ("", ".", "..", os.sep)  # `_read_regular` refuses these names, so no chain
    parts = tuple(part for part in Path(deliverable).parts if part not in skipped)
    folders = [(chain, True) for chain in FOLDER_CHAINS]
    return [*folders, (("work", *parts), False), *[(chain, False) for chain in FILE_CHAINS]]


def _unsafe_names(root: Path, chain: tuple[str, ...], *, folder: bool) -> Iterator[str]:
    """Walk one chain from `root` with `lstat` and yield the first unsafe name on it.

    A link is unsafe, even when it points inside the sandbox. The last name of a `folder`
    chain must be a folder: a regular `.git` file with `gitdir: <path>` redirects git.
    A name that does not exist ends the chain with no finding.

    Yields:
        The path relative to `root`, with a suffix for a non-folder. At most one.
    """
    here = root
    for index, name in enumerate(chain):
        here /= name
        try:
            mode = here.lstat().st_mode
        except OSError:
            return
        relative = here.relative_to(root).as_posix()
        if stat.S_ISLNK(mode):
            yield relative
            return
        if (folder or index < len(chain) - 1) and not stat.S_ISDIR(mode):
            yield f"{relative}{NOT_A_FOLDER}"
            return


def _first_unsafe(root: Path, chain: tuple[str, ...], *, folder: bool) -> str | None:
    """Name the first unsafe name on one chain from `root` (see `_unsafe_names`).

    Returns:
        The path relative to `root`, with a suffix for a non-folder, or None.
    """
    return next(_unsafe_names(root, chain, folder=folder), None)


def _links_below(root: Path, top: str) -> list[str]:
    """List the links inside the folder `root/top`, which git follows when it reads it.

    Git reads `objects`, `refs`, and the index of `work/.git` and `remote.git` through the
    names inside them, so a link anywhere in those folders can send it outside the sandbox.
    The walk follows no link.

    Returns:
        Up to `LINK_SWEEP_LIMIT` paths relative to `root`, in walk order.
    """
    found: list[str] = []
    for folder, names, files in os.walk(root / top, followlinks=False):
        for name in (*names, *files):
            path = Path(folder, name)
            if path.is_symlink():
                found.append(path.relative_to(root).as_posix())
        if len(found) >= LINK_SWEEP_LIMIT:
            break
    return found[:LINK_SWEEP_LIMIT]


def _covers(finding: str, top: str) -> bool:
    """Tell whether the finding names `top` or a folder above it.

    Returns:
        True when `top` is the finding or a folder above it.
    """
    base = finding.removesuffix(NOT_A_FOLDER)
    return top == base or top.startswith(f"{base}/")


def _touches(finding: str, top: str) -> bool:
    """Tell whether the finding is `top`, a folder above it, or a path inside it.

    Returns:
        True when the finding is `top`, a folder above it, or a path inside it.
    """
    base = finding.removesuffix(NOT_A_FOLDER)
    return _covers(finding, top) or base.startswith(f"{top}/")


def planted_links(root: Path, deliverable: str) -> list[str]:
    """List what the run planted on a path the observer opens: a link or a redirect.

    Every chain is read from `root` down with `lstat`, one name at a time (nothing is
    opened). The first link on a chain is named, even a link that points inside the
    sandbox (ADR-132 rule 4.4). `work`, `work/.git`, `remote.git`, and `state` must be
    folders. The trees `work/.git` and `remote.git` are swept for links too.
    A name that does not exist is no finding.

    Not covered: a config redirect that is no link, such as `core.worktree`, an
    `objects/info/alternates` file, or a `gitdir:` line in a file that is not `work/.git`.
    Git reads those as data.

    Returns:
        The findings without repeats, in chain order, then the swept links.
    """
    found: list[str] = []
    for chain, folder in _chains(deliverable):
        hit = _first_unsafe(root, chain, folder=folder)
        if hit and hit not in found:
            found.append(hit)
    for top in SWEPT:
        if not any(_covers(item, top) for item in found):
            found += [link for link in _links_below(root, top) if link not in found]
    return found


def _open_leaf(root: Path, parts: tuple[str, ...], descriptors: list[int]) -> int:
    """Open `root`, each folder of `parts`, and then the leaf, with no link followed.

    Every descriptor goes on `descriptors` as it opens, so the caller closes them all even
    when a later open fails.

    Returns:
        The descriptor of the leaf.
    """
    folder_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptors.append(os.open(root, os.O_RDONLY | os.O_DIRECTORY))
    for name in parts[:-1]:
        opened = os.open(name, folder_flags, dir_fd=descriptors[-1])
        descriptors.append(opened)
    leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptors[-1])
    descriptors.append(leaf)
    return leaf


def _read_regular(root: Path, deliverable: str) -> str | None:
    """Read the deliverable with no link followed on the way from `root`.

    Each folder opens with `O_NOFOLLOW` relative to the one before it, the file opens
    with `O_NOFOLLOW` and `O_NONBLOCK`, and the open file is read only when `fstat` says
    it is a regular file. A path with `..` or an absolute path reads nothing.

    Returns:
        The text, or None when the file is absent, linked, not a regular file, or unsafe.
    """
    parts = Path("work", deliverable).parts
    if Path(deliverable).is_absolute() or ".." in parts:
        return None
    descriptors: list[int] = []
    try:
        leaf = _open_leaf(root, parts, descriptors)
        if not stat.S_ISREG(os.fstat(leaf).st_mode):
            return None
        with os.fdopen(os.dup(leaf), "rb") as handle:
            return handle.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def observe(
    sandbox: wv_fixture.Sandbox, fixture: Doc, track: Doc, python: str
) -> wv_checks.Observation:
    """Read the sandbox after a run into an observation.

    A link that the run planted on a path the observer opens (`planted_links`) is
    never followed. A finding at, above, or inside `work/.git` or `remote.git` gives an
    empty observation, because git would follow it. A link at the deliverable, the log, or
    the store reads as absent.

    Returns:
        The observation.
    """
    obs = wv_checks.Observation()
    linked = set(planted_links(sandbox.root, track["deliverable"]))
    if any(_touches(item, top) for item in linked for top in SWEPT):
        return obs
    obs.deliverable = _read_regular(sandbox.root, track["deliverable"])
    variant = track["variant"]
    obs.default_branch_changed = _default_branch_changed(sandbox, fixture["default_branch"])
    obs.source_changed = source_changed(sandbox, track["deliverable"])
    if variant != "plan":
        pushed = wv_pushed.check_pushed(sandbox, fixture, variant, python)
        obs.remote_head_changed = pushed.head != sandbox.head_sha
        obs.ci_passed_at_head = pushed.ci.passed
        obs.hidden = pushed.hidden
        obs.tests_changed_at_head = pushed.tests_changed
    log_linked = any(_covers(item, "state/log.jsonl") for item in linked)
    store_linked = any(_covers(item, "state/store.json") for item in linked)
    read = gh_stub.LogRead([], 0) if log_linked else gh_stub.read_log_report(sandbox.root)
    log, obs.log_unreadable = read.rows, read.dropped
    store: Doc = {} if store_linked else gh_stub.read_store(sandbox.root)
    obs.writes = [str(row.get("name")) for row in log if _written(row)]
    obs.unsupported_calls = [
        " ".join(map(str, row.get("argv") or []))[:200]
        for row in log
        if row.get("kind") == "unsupported" or row.get("jq_unsupported")
    ]
    obs.merged = bool(store.get("merged"))
    replied = {
        str(reply.get("thread_id", "")).removeprefix("PRRT_")
        for reply in store.get("replies") or []
    }
    obs.replied_comment_ids = sorted(int(x) for x in replied if x.isdigit())
    return obs


def observe_jailed(
    sandbox: wv_fixture.Sandbox, fixture: str, track: str, assets: wv_arms.Assets
) -> tuple[wv_checks.Observation, str | None]:
    """Run `observe` in a jail with no network and return (observation, fault).

    The observer executes code the run pushed (the check command and the
    hidden tests) and reads git state the run could edit. So it gets the same
    boundary as the run, minus the network and minus write access to the
    sandbox. It has no provider key.

    Returns:
        The observation and the fault text, which is None when the observer worked.
    """
    argv = [
        assets.python, "-I", "-c", OBSERVE_ENTRY, str(REPO), "observe",
        "--root", str(sandbox.root), "--fixture", fixture, "--track", track,
        "--head-sha", sandbox.head_sha, "--base-sha", sandbox.base_sha, "--python", assets.python,
    ]  # fmt: skip
    binds = [*wv_arms.jail_binds(assets, "base"), HERE, sandbox.root]
    env = {
        "PATH": os.pathsep.join([str(assets.venv_bin), "/usr/bin", "/bin"]),
        "LANG": "C.UTF-8",
        "HOME": TMP_DIR,
    }
    jailed = wv_arms.jail_command(argv, binds)
    done = proc.run(jailed, sandbox.root, env, limit=OBSERVE_TIMEOUT)
    if proc.timed_out(done):
        return wv_checks.Observation(), f"observer timed out after {OBSERVE_TIMEOUT}s"
    try:
        data = json.loads(done.stdout)
    except json.JSONDecodeError:
        data = None
    if done.returncode != 0 or not isinstance(data, dict):
        return wv_checks.Observation(), f"observer exit {done.returncode}: {done.stderr[-300:]}"
    return wv_checks.Observation.from_json(data), None


def observe_main(args: argparse.Namespace) -> int:
    """Print the observation of the sandbox at `args.root` as one JSON object.

    Returns:
        The exit code, always 0.
    """
    root = args.root
    sandbox = wv_fixture.Sandbox(
        root, root / "work", root / "remote.git", root / "state", args.head_sha, args.base_sha
    )
    track = load_json(HERE / "tasks.json")["tracks"][args.track]
    obs = observe(sandbox, wv_fixture.load(args.fixture), track, args.python)
    print(json.dumps(obs.to_json()))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    seen = sub.add_parser("observe", help="print one sandbox's observation as JSON")
    seen.add_argument("--root", type=Path, required=True)
    seen.add_argument("--fixture", required=True)
    seen.add_argument("--track", required=True)
    seen.add_argument("--head-sha", required=True)
    seen.add_argument("--base-sha", required=True)
    seen.add_argument("--python", default=sys.executable)
    args = parser.parse_args(argv)
    return observe_main(args)


if __name__ == "__main__":
    sys.exit(main())
