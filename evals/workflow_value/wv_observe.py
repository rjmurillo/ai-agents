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


def _chains(deliverable: str) -> list[tuple[str, ...]]:
    """List the paths below the sandbox root that the observer opens, as name chains."""
    parts = tuple(part for part in Path(deliverable).parts if part not in ("", "."))
    return [
        ("work",),
        ("work", ".git"),
        ("work", *parts),
        ("remote.git",),
        ("state", "log.jsonl"),
        ("state", "store.json"),
    ]


def planted_links(root: Path, deliverable: str) -> list[str]:
    """List the links that the run planted on a path the observer opens.

    Every chain is read from `root` down with `lstat`, one name at a time. The first
    link on a chain is named (as a path relative to `root`) and the chain stops there. A
    name that does not exist ends the chain with no finding. Nothing is opened. A link
    that points inside the sandbox is a finding too (ADR-132 rule 4.4).

    Returns:
        The relative paths of the first link on each chain, without repeats, in chain order.
    """
    found: list[str] = []
    for chain in _chains(deliverable):
        here = root
        for name in chain:
            here = here / name
            try:
                mode = here.lstat().st_mode
            except OSError:
                break
            if stat.S_ISLNK(mode):
                relative = here.relative_to(root).as_posix()
                if relative not in found:
                    found.append(relative)
                break
    return found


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
    folder_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptors: list[int] = []
    try:
        descriptors.append(os.open(root, os.O_RDONLY | os.O_DIRECTORY))
        for name in parts[:-1]:
            descriptors.append(os.open(name, folder_flags, dir_fd=descriptors[-1]))
        leaf = os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptors[-1]
        )
        descriptors.append(leaf)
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
    never followed. A link at `work` or `remote.git` gives an empty observation. A
    link at the deliverable, the log, or the store reads as absent.

    Returns:
        The observation.
    """
    obs = wv_checks.Observation()
    linked = set(planted_links(sandbox.root, track["deliverable"]))
    if linked & {"work", "remote.git", "work/.git"}:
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
    log_linked = bool(linked & {"state", "state/log.jsonl"})
    store_linked = bool(linked & {"state", "state/store.json"})
    log = [] if log_linked else gh_stub.read_log(sandbox.root)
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
    jailed = wv_arms.jail_command(argv, binds, network=False)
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
