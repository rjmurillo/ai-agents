"""Freeze manifest: the hash of every file a scored run depends on.

A scored run depends on the task set and rubric (`tasks.json`), the registered
splits (`splits.json`), the fixtures, and the code that builds the arms, runs,
observes, checks, judges, and scores. `manifest` hashes each of those files.
The freeze commit writes that manifest into `protocol.json` under `frozen`.
From then on `problems` names each file that differs from it, the runner
refuses to start when one does, and a test checks it at every commit.

Outside the freeze, on purpose: the files in `UNFROZEN` only render scored
rows or produce no scored row. The command runner is `forge/runner.py`, a
file of the manifest, so the manifest covers the code of every process start.
The lean arm is built by `scripts/build_lean_plugin.py`, which the manifest does
not cover. The freeze records its hash under `frozen.lean_builder_sha256`, and
`problems` names a builder that differs from it.
`protocol.json` cannot hold the hash of its own bytes, so `frozen.protocol`
holds the hash of its fields without the `frozen` block, and each run folder
records the file hash it ran under.

Usage:
  python -m evals.workflow_value.wv_freeze show
  python -m evals.workflow_value.wv_freeze check
  python -m evals.workflow_value.wv_freeze write

Exit codes: 0 no problem, 1 a frozen file differs, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

from .forge.atomic import atomic_write

if TYPE_CHECKING:
    from .wv_types import Doc

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PACKAGE = "evals/workflow_value"
FROZEN_GLOBS = (
    f"{PACKAGE}/*.py",
    f"{PACKAGE}/forge/*.py",
    f"{PACKAGE}/tasks.json",
    f"{PACKAGE}/splits.json",
    f"{PACKAGE}/fixtures/*/*.json",
)
UNFROZEN = (
    f"{PACKAGE}/wv_report.py",
    f"{PACKAGE}/wv_report_publish.py",
    f"{PACKAGE}/wv_report_sections.py",
    f"{PACKAGE}/wv_replicate.py",
    f"{PACKAGE}/wv_replicate_tables.py",
    f"{PACKAGE}/wv_report_cost.py",
    f"{PACKAGE}/wv_report_tables.py",
    f"{PACKAGE}/wv_report_notes.py",
    f"{PACKAGE}/wv_report_inputs.py",
    f"{PACKAGE}/wv_probes.py",
)
# The script that builds the lean arm. The manifest does not cover it, so the freeze
# records its hash, and `problems` reports a script that differs.
LEAN_BUILDER = "scripts/build_lean_plugin.py"
EXPERIMENT = "experiment.json"
ROW_PROTOCOL_BINDING = "row_protocol_sha256"
INVOCATIONS = "invocations.jsonl"


def sha256_file(path: Path) -> str:
    """Hash a file with line ends read as LF, so a checkout setting cannot change it.

    Returns:
        The hex digest.
    """
    return _sha256_bytes(path.read_bytes())


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def read_protocol(path: Path) -> tuple[Doc, str]:
    """Parse and hash the same snapshot of a protocol file."""
    raw = path.read_bytes()
    return json.loads(raw.decode("utf-8")), _sha256_bytes(raw)


def manifest(repo: Path) -> dict[str, str]:
    """Hash every frozen file under `repo`.

    Returns:
        The hex digest per path, relative to `repo`, in path order.
    """
    paths = {
        path.relative_to(repo).as_posix()
        for pattern in FROZEN_GLOBS
        for path in repo.glob(pattern)
        if path.is_file()
    }
    return {name: sha256_file(repo / name) for name in sorted(paths - set(UNFROZEN))}


def digest(files: dict[str, str]) -> str:
    """Fold a manifest into one hash.

    Returns:
        The hex digest over the sorted `path hash` lines.
    """
    lines = "".join(f"{name} {files[name]}\n" for name in sorted(files))
    return hashlib.sha256(lines.encode()).hexdigest()


def fields_digest(cfg: Doc) -> str:
    """Hash the protocol fields, without the `frozen` block.

    Returns:
        The hex digest over the canonical JSON text.
    """
    fields = {name: value for name, value in cfg.items() if name != "frozen"}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def problems(cfg: Doc, repo: Path) -> list[str]:
    """Compare the files under `repo` with the manifest a frozen protocol holds.

    A protocol whose `status` is not `frozen` has no manifest to hold, so it
    gives no problem.

    Returns:
        One line per file that changed, is missing, or is not registered. One line
        when `frozen.digest` does not match the stored file hashes.
    """
    if cfg.get("status") != "frozen":
        return []
    registered = dict((cfg.get("frozen") or {}).get("files") or {})
    if not registered:
        return ["the protocol is frozen and holds no manifest"]
    current = manifest(repo)
    held = (cfg.get("frozen") or {}).get("protocol")
    found = (
        [] if held == fields_digest(cfg) else ["protocol.json: a field changed after the freeze"]
    )
    if (cfg.get("frozen") or {}).get("digest") != digest(registered):
        found.append("protocol.json: frozen.digest does not match the stored file hashes")
    found += [
        f"{name}: changed after the freeze"
        for name in sorted(set(registered) & set(current))
        if registered[name] != current[name]
    ]
    found += [f"{name}: registered and missing" for name in sorted(set(registered) - set(current))]
    found += [f"{name}: not registered" for name in sorted(set(current) - set(registered))]
    return found + _builder_problems(cfg.get("frozen") or {}, repo)


def _builder_problems(frozen: Doc, repo: Path) -> list[str]:
    """Compare the lean builder script under `repo` with the hash stored at the freeze.

    Returns:
        One line when the script is missing, the frozen block holds no hash, or it differs.
    """
    script = repo / LEAN_BUILDER
    if not script.is_file():
        return [f"{LEAN_BUILDER}: missing"]
    if "lean_builder_sha256" not in frozen:
        return [f"{LEAN_BUILDER}: the frozen block holds no lean_builder_sha256"]
    held = frozen["lean_builder_sha256"]
    return [] if held == sha256_file(script) else [f"{LEAN_BUILDER}: changed after the freeze"]


def freeze_identity(protocol: Path, repo: Path) -> Doc:
    cfg, sha = read_protocol(protocol)
    return _identity(cfg, sha, repo)


def _identity(cfg: Doc, sha: str, repo: Path) -> Doc:
    return {
        "protocol_sha256": sha,
        "manifest_digest": digest(manifest(repo)),
        "lean_builder_sha256": sha256_file(repo / LEAN_BUILDER),
        "arm_commit": cfg.get("arm_commit"),
        "status": cfg.get("status"),
    }


def stamp(out: Path, protocol: Path, repo: Path, *, expected_sha: str | None = None) -> list[str]:
    """Bind the run folder `out` to one protocol and one set of frozen files.

    The first call claims `experiment.json`. Later starts must match the recorded
    protocol, manifest, and lean builder. Successful starts append to `invocations.jsonl`.

    Returns:
        One line per problem. An empty list means the run can start.
    """
    cfg, sha = read_protocol(protocol)
    if expected_sha is not None and sha != expected_sha:
        return ["the protocol changed after the slot plan was built"]
    found = problems(cfg, repo)
    if not (repo / LEAN_BUILDER).is_file():
        return [*dict.fromkeys([*found, f"{LEAN_BUILDER}: missing"])]
    now = _identity(cfg, sha, repo)
    record = out / EXPERIMENT
    if record.is_file():
        found += _mismatches(json.loads(record.read_text(encoding="utf-8")), now)
    if not found:
        out.mkdir(parents=True, exist_ok=True)
        stamped = {**now, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if not claim(record, json.dumps(stamped, indent=1)):
            found = _mismatches(json.loads(record.read_text(encoding="utf-8")), now)
        if not found:
            with (out / INVOCATIONS).open("a", encoding="utf-8") as log:
                log.write(json.dumps(stamped) + "\n")
    return found


def _mismatches(first: Doc, now: Doc) -> list[str]:
    """Compare the record of a run folder with the identity of this start.

    Returns:
        One line per value that differs.
    """
    return [
        f"{name}: the run folder holds attempts of another value ({first.get(name)})"
        for name in ("protocol_sha256", "manifest_digest", "lean_builder_sha256", "arm_commit")
        if first.get(name) != now[name]
    ]


def claim(record: Path, text: str) -> bool:
    """Create `record` with `text` unless it exists. The check and the create are one step.

    Another runner process that starts at the same time cannot also create the
    file: `os.link` fails when the target exists, and the record is complete
    when it appears.

    Returns:
        True when this call created the record, False when another start did.
    """
    tmp = record.with_name(f"{record.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.link(tmp, record)
    except FileExistsError:
        return False
    finally:
        tmp.unlink()
    return True


def write(protocol: Path, repo: Path) -> Doc:
    """Set `status` to `frozen` and store the current manifest in the protocol file.

    Returns:
        The protocol document that was written.
    """
    cfg = json.loads(protocol.read_text(encoding="utf-8"))
    files = manifest(repo)
    cfg["status"] = "frozen"
    cfg["frozen"] = {
        "protocol": fields_digest(cfg),
        "digest": digest(files),
        "files": files,
        "lean_builder_sha256": sha256_file(repo / LEAN_BUILDER),
        ROW_PROTOCOL_BINDING: True,
    }
    atomic_write(protocol, json.dumps(cfg, indent=2) + "\n")
    return dict(cfg)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("cmd", choices=("show", "check", "write"))
    parser.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    args = parser.parse_args(argv)
    if not args.protocol.is_file():
        print(f"error: no protocol file at {args.protocol}", file=sys.stderr)
        return 2
    if args.cmd == "show":
        files = manifest(REPO)
        print(json.dumps({"digest": digest(files), "files": files}, indent=1))
        return 0
    if args.cmd == "write":
        cfg = write(args.protocol, REPO)
        print(f"frozen: {len(cfg['frozen']['files'])} files, digest {cfg['frozen']['digest']}")
        return 0
    found = problems(json.loads(args.protocol.read_text(encoding="utf-8")), REPO)
    for line in found:
        print(line)
    print(f"{len(found)} problems")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
