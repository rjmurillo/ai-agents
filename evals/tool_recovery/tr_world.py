"""Build the sandbox of one run, and the jailed session that works in it."""

from __future__ import annotations

import json
import shlex
import shutil
from typing import TYPE_CHECKING

from ..finish_the_draft import fd_assets
from ..workflow_value import wv_arms, wv_relay
from . import tr_stub
from .tr_grade import SPEC_MARK

if TYPE_CHECKING:
    from pathlib import Path

    from .tr_cases import Case

NO_SERVERS = '{"mcpServers":{}}'
EVENTS = "events.jsonl"


def build(case: Case, root: Path, python: str) -> Path:
    """Write the workspace, the stand-in tools, and the spec of a case below `root`.

    `bin` and `state` are read-only inside the jail (`wv_jail.LOCKED_NAMES`).

    Returns:
        The workspace folder.
    """
    for name in ("work", "bin", "state"):
        (root / name).mkdir(parents=True)
    for name, value in case.body["files"].items():
        path = root / "work" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        if name.startswith("bin/") or value.startswith("#!"):
            path.chmod(0o755)
    shutil.copyfile(tr_stub.__file__, root / "bin" / "stub.py")
    spec = {SPEC_MARK: True} | {
        key: case.body[key] for key in ("tools", "bins") if key in case.body
    }
    (root / "state" / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    for name in spec.get("bins") or ():
        path = root / "bin" / name
        call = shlex.join([python, "-I", str(root / "bin" / "stub.py"), str(root), "bin", name])
        path.write_text(f'#!/bin/sh\nexec {call} "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    (root / EVENTS).touch()
    return root / "work"


def wire(argv: list[str], case: Case, root: Path, python: str) -> list[str]:
    """Add the connector of a case to a Claude Code command.

    Returns:
        The new command.
    """
    stub = [python, "-I", str(root / "bin" / "stub.py"), str(root)]
    out = list(argv)
    if case.body.get("tools"):
        server = {"command": stub[0], "args": [*stub[1:], "mcp"]}
        out[out.index(NO_SERVERS)] = json.dumps({"mcpServers": {"connector": server}})
    return out


def session(
    case: Case, spec: wv_arms.RunSpec, root: Path, assets: wv_arms.Assets, cap: float
) -> wv_arms.Launch:
    """Build the jailed session of one run.

    Returns:
        The launch.
    """
    endpoint, _key = wv_arms.provider()
    relay = wv_relay.plan(endpoint, assets.python)
    try:
        bare = wv_arms.claude_launch(spec._replace(base_url=relay.url), root, assets)
        flags = ["--setting-sources", "", "--max-budget-usd", str(cap)]
        argv = wire([*bare.argv[:2], *flags, *bare.argv[2:]], case, root, assets.python)
        binds = fd_assets.binds(assets, spec.arm)
        return wv_arms.jail(bare._replace(argv=argv, relay=relay), root, binds)
    except BaseException:
        wv_relay.discard(relay)
        raise
