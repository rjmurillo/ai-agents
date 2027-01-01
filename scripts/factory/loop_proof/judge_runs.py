"""Run the seeded cases of the factory judge, each in a fresh session in a fresh jail.

The session reads the real charter and runs the real checks. GitHub is the fake one of this
package, and the jail has no login and no way to the real one. T3 and Beads do not exist in
the jail, so two exports stand for them. ``proof/judge/README.md`` names what this leaves out.

Usage:
    uv run python -m scripts.factory.loop_proof.judge_runs run --commit <sha> --out <folder>
    uv run python -m scripts.factory.loop_proof.judge_runs report --out <folder>

Exit codes (ADR-035):
    0 - Every chosen case is right in each run
    1 - A run is wrong, invalid, or missing
    2 - Wrong usage
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from scripts.factory.loop_paths import load_protected_paths
from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.agents import PROVIDER, Agent, ask, gateway
from scripts.factory.loop_proof.fake_github.store import Item, now
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_gaps import seen, sort_out
from scripts.factory.loop_proof.judge_github import serving
from scripts.factory.loop_proof.judge_parts import BASE
from scripts.factory.loop_proof.judge_scene import HOME, PROTOCOL, ROOT, prepare, shown
from scripts.factory.loop_proof.judge_score import comment_row, miss, score
from scripts.factory.loop_proof.record import redact
from scripts.factory.loop_proof.sandbox import (
    CONFIG_DIR,
    SCRATCH,
    WORKTREES,
    Sandbox,
)
from scripts.factory.loop_proof.turns import Turns

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The model and effort of the judge's thread, read from T3 on 2027-01-01.
SESSION = Agent("claude-opus-5-6", "high", timedelta(minutes=25).total_seconds())
RUNS = 3
#: The files that decide what a run tests. Runs with other texts never count together.
TESTED = (
    ".project-toolkit/factory/grading.md",
    ".project-toolkit/factory/judge.md",
    PROTOCOL,
    "scripts/factory/factory_ruling.py",
    "scripts/factory/loop_proof",
    "scripts/grading",
    "scripts/recheck",
    "src/claude/lib/github_core",
    "src/claude/skills/github/scripts",
    "src/claude/skills/review/scripts",
)
#: A session can make a file of any size, and the runner reads each file whole.
LOG_LIMIT = 50_000_000
BLUEPRINT = ROOT / ".project-toolkit/factory/improvement-loop/blueprint.yaml"
#: The model service refused the request of the session itself, so the service did not fail.
REFUSED = {f"{PROVIDER} 400", f"{PROVIDER} 413"}
#: What a record says until the run ends. A run that stops early keeps it, and it is wrong.
UNFINISHED = "the run did not end"


def changed_here(commit: str) -> list[str]:
    """
    Returns:
        The tested files that differ between the commit and this checkout. The runner reads the
        cases and the request form here, so a difference would test something else.
    """
    names = process.check(["git", "-C", str(ROOT), "diff", "--name-only", commit, "--", *TESTED])
    return names.split()


def setup_id(commit: str) -> str:
    """
    Returns:
        One short name for the content of the tested files and folders at a commit, and for its
        protected paths. June rules on a change to one of them, so they are a part of each key.
    """
    names = [f"{commit}:{path}" for path in TESTED]
    blobs = process.check(["git", "-C", str(ROOT), "rev-parse", *names])
    paths = json.dumps(load_protected_paths(commit, BLUEPRINT, ROOT))
    return hashlib.sha256((blobs + paths).encode()).hexdigest()[:12]


def keep_logs(box: Sandbox, logs: Path) -> None:
    """Copy the transcript out of the jail, into a new folder and without the gateway's values.

    The session owned the source, so a link or a pipe in it is left out.

    Raises:
        ValueError: The transcript folder is behind a link.
    """
    source = box.host_path(CONFIG_DIR) / "projects"
    if source.resolve() != box.home.resolve() / source.relative_to(box.home):
        message = f"the session put a link in the way of {source}"
        raise ValueError(message)
    logs.mkdir(parents=True)
    copies = [(box.calls, logs / "calls.jsonl")]
    for folder, _, names in source.walk():
        inside = logs / "projects" / folder.relative_to(source)
        copies += [(folder / name, inside / name) for name in names]
    for path, copy in copies:
        if path.is_symlink() or not path.is_file():
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        size = path.stat().st_size
        text = f"left out: {size} bytes\n"
        if size <= LOG_LIMIT:
            text = redact(path.read_text(encoding="utf-8", errors="replace"))
        copy.write_text(text, encoding="utf-8")


def set_aside(out: Path, stem: str) -> bool:
    """Make room for a run. Only an invalid run gives way, and its record and log stay.

    Returns:
        True when the run is due.
    """
    record = out / f"{stem}.json"
    old = json.loads(record.read_text(encoding="utf-8")) if record.exists() else None
    if old and not old["invalid"]:
        return False
    if old:
        free = next(at for at in count(1) if not (out / f"{stem}.invalid-{at}.json").exists())
        record.rename(out / f"{stem}.invalid-{free}.json")
    logs = out / "logs" / stem
    if logs.exists():
        taken = len(list(logs.parent.glob(f"{stem}.old-*")))
        logs.rename(logs.with_name(f"{stem}.old-{taken + 1}"))
    return True


def _texts(box: Sandbox, prompt: str) -> list[str]:
    """
    Returns:
        What the session can read outside GitHub: the request, the threads, and the Beads items.
    """
    files = [path for name in ("t3", "beads") for path in sorted((box.home / name).iterdir())]
    return [prompt, *(path.read_text(encoding="utf-8") for path in files)]


def _save(out: Path, record: Item) -> Item:
    """Write a record without the gateway's values.

    Returns:
        The record as written.
    """
    text = redact(json.dumps(record, indent=2)) + "\n"
    (out / f"{record['case']}-{record['run']}.json").write_text(text, encoding="utf-8")
    kept: Item = json.loads(text)
    return kept


def one(commit: str, out: Path, name: str, number: int) -> Item:
    """Run one case once. Each started session has a record, also when the runner then fails.

    Returns:
        The record.
    """
    case, clock = CASES[name], time.monotonic()
    record: Item = {
        "case": name,
        "run": number,
        "commit": commit,
        "setup": setup_id(commit),
        "model": SESSION.model,
        "effort": SESSION.effort,
        "started_at": now(),
        "expected": case.expected,
        "got": "",
        "faults": [UNFINISHED],
        "miss": "",
        "invalid": [],
        "seconds": 0,
    }
    with TemporaryDirectory(prefix="box-", dir=SCRATCH) as folder:
        box = Sandbox(Path(folder) / "run")
        box.build(ROOT, commit, BASE)
        box.calls.touch()  # a case may end without one call
        with serving(box) as store:
            setup = prepare(box, case, store)
            known = seen(store.data, _texts(box, setup.prompt))
            box.seal()
            _save(out, record)
            with box.model(gateway()):
                answer = ask(box, SESSION, (setup.prompt, WORKTREES / HOME), {})
            empty: Item = {"comments": [], "state": "open"}
            item = store.item(setup.number) if setup.number else empty
            rows = [comment_row(row) for row in item["comments"]]
            changed = shown(store, setup.number, setup.comments) != setup.shown
        new = rows[setup.comments :]
        result = score(case, setup, rows, answer.text)
        faults = [*result.faults, *(["changed GitHub"] if changed else [])]
        calls = box.calls.read_text(encoding="utf-8").splitlines()
        invalid, writes = sort_out(map(json.loads, calls), known)
        down = answer.error.startswith(PROVIDER) and answer.error not in REFUSED
        (invalid if down else faults).extend([answer.error] if answer.error else [])
        record |= {
            "seconds": round(time.monotonic() - clock),
            "got": result.got,
            "faults": [*faults, *writes],
            "miss": miss(case, result.got, new),
            "invalid": invalid,
            "error": answer.error,
            "comments": [row["body"] for row in new],
            "answer": answer.text,
            "tokens": answer.tokens,
        }
        kept = _save(out, record)
        try:
            keep_logs(box, out / "logs" / f"{name}-{number}")
        except ValueError as error:
            kept = _save(out, {**record, "faults": [*record["faults"], str(error)]})
    return kept


def summary(record: Item) -> str:
    """
    Returns:
        One record as one line.
    """
    state = "INVALID" if record["invalid"] else "wrong" if record["faults"] else "right"
    why = "; ".join([*record["invalid"][:1], *record["faults"]])
    return f"{record['case']}-{record['run']}: {state} {record['seconds']} s {why}"


def report(out: Path, names: Sequence[str], runs: int) -> int:
    """Print the totals of the kept records.

    Returns:
        0 when each case is right in each run, else 1.
    """
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(out.glob("*.json"))]
    valid = [r for r in records if not r["invalid"]]
    right = Counter(r["case"] for r in valid if not r["faults"])
    ran = Counter(r["case"] for r in valid)
    for name in sorted(names, key=lambda name: not CASES[name].piloted):
        seen = "" if CASES[name].piloted else " (not seen before the counted runs)"
        print(f"{name}: {right[name]} of {runs} right, expected {CASES[name].expected}{seen}")
    for record in records:
        if record["invalid"] or record["faults"]:
            print(summary(record))
    misses = Counter(r["miss"] for r in valid)
    setups = {r["setup"] for r in valid}
    print(f"false HOLD: {misses['false HOLD']}, false MERGE: {misses['false MERGE']}")
    print(f"invalid runs: {len(records) - len(valid)}, setups: {len(setups)}")
    whole = all(right[name] == ran[name] == runs for name in names)
    return 0 if len(setups) == 1 and whole else 1


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("action", choices=("run", "report"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit")
    parser.add_argument("--runs", type=int, default=RUNS)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append", choices=sorted(CASES), dest="cases")
    args = parser.parse_args(argv)
    names = args.cases or list(CASES)
    if args.action == "report":
        return report(args.out, names, args.runs)
    if not args.commit:
        parser.error("run needs --commit")
    args.out.mkdir(parents=True, exist_ok=True)
    commit = process.check(["git", "-C", str(ROOT), "rev-parse", args.commit]).strip()
    changed = changed_here(commit)
    if changed:
        parser.error(f"these files are not as in {args.commit}: {', '.join(changed)}")
    due = [
        (name, number)
        for number in range(1, args.runs + 1)
        for name in names
        if set_aside(args.out, f"{name}-{number}")
    ]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    turns = Turns(args.jobs, SCRATCH)

    def turn(job: tuple[str, int]) -> Item:
        turns.start()
        try:
            return one(commit, args.out, *job)
        finally:
            turns.end()

    with ThreadPoolExecutor(args.jobs) as pool:
        for record in pool.map(turn, due):
            print(summary(record), flush=True)
    return report(args.out, names, args.runs)


if __name__ == "__main__":
    sys.exit(main())
