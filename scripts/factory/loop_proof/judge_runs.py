"""Run the seeded cases of the factory judge, each in a fresh session in a fresh jail.

The session reads the real charter and runs the real checks. GitHub is the fake one of this
package, and the jail has no login and no way to the real one. T3 and Beads do not exist in
the jail, so two exports stand for them. ``proof/judge/README.md`` names what this leaves out.

Usage:
    uv run python -m scripts.factory.loop_proof.judge_runs run --commit <sha> --out <folder>
    uv run python -m scripts.factory.loop_proof.judge_runs report --out <folder>
    uv run python -m scripts.factory.loop_proof.judge_runs starts --out <folder>

Exit codes (ADR-035):
    0 - Every chosen case is right in each run, or the list of what each run started is printed
    1 - A run is wrong, invalid, or missing
    2 - Wrong usage
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.factory.loop_paths import load_protected_paths
from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.agents import PROVIDER, Agent, ask, clean, gateway, redact
from scripts.factory.loop_proof.fake_github.server import receipts
from scripts.factory.loop_proof.fake_github.store import Item, now
from scripts.factory.loop_proof.judge_cases import CASES
from scripts.factory.loop_proof.judge_gaps import Sorted, seen, sort_out
from scripts.factory.loop_proof.judge_github import serving
from scripts.factory.loop_proof.judge_origin import Judged, foreign_runs, judged
from scripts.factory.loop_proof.judge_parts import BASE
from scripts.factory.loop_proof.judge_scene import HOME, PROTOCOL, ROOT, prepare, shown
from scripts.factory.loop_proof.judge_score import comment_row, miss, score
from scripts.factory.loop_proof.judge_starts import listed
from scripts.factory.loop_proof.sandbox import CONFIG_DIR, SCRATCH, WORKTREES, Sandbox
from scripts.factory.loop_proof.turns import Turns

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_proof.agents import Answer
    from scripts.factory.loop_proof.fake_github.store import Store
    from scripts.factory.loop_proof.judge_parts import Case
    from scripts.factory.loop_proof.judge_scene import Setup
    from scripts.grading.rulings import Row

#: The model and effort of the judge's thread, read from T3 on 2027-01-01.
SESSION = Agent("claude-opus-5-6", "high", timedelta(minutes=25).total_seconds())
RUNS = 3
#: The files that decide what a run tests. Runs with other texts never count together.
TESTED = (
    ".project-toolkit/factory/grading.md",
    ".project-toolkit/factory/judge.md",
    ".project-toolkit/pr-checks/dispositions.json",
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
#: Above these numbers the round stops, and the factory supervisor decides.
REPEATS = 2
INVALID_LIMIT = 8
#: A person gives a record this name after the host itself failed. No program decides that.
HOST_FAILURE = ".host-"
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")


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
    copies = [(box.calls, logs / "calls.jsonl"), (receipts(box.calls), logs / "received.jsonl")]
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


def _stem(record: Item) -> str:
    return f"{record['case']}-{record['run']}"


def _save(out: Path, record: Item) -> None:
    """Write a record without the gateway's values, and never half of one."""
    part = out / f"{_stem(record)}.part"
    part.write_text(json.dumps(clean(record), indent=2) + "\n", encoding="utf-8")
    part.replace(out / f"{_stem(record)}.json")


def kept_records(out: Path) -> list[Item]:
    """
    Returns:
        Each record of a round but those that a failure of the host ended.
    """
    files = [path for path in sorted(out.glob("*.json")) if HOST_FAILURE not in path.name]
    return [json.loads(path.read_text(encoding="utf-8")) for path in files]


def limit_reached(out: Path) -> str:
    """
    Returns:
        Why no other run may start, or nothing.
    """
    tries = Counter(_stem(record) for record in kept_records(out) if record["invalid"])
    if tries.total() > INVALID_LIMIT:
        return f"{tries.total()} invalid runs, and the limit is {INVALID_LIMIT}"
    spent = sorted(stem for stem, tried in tries.items() if tried > REPEATS)
    return f"invalid after {REPEATS} repeats: {', '.join(spent)}" if spent else ""


class After(NamedTuple):
    """What the session left behind."""

    rows: list[Row]
    changed: bool
    calls: list[Item]


def _after(box: Sandbox, setup: Setup, store: Store) -> After:
    """
    Returns:
        The comments, whether anything else changed, and the calls.
    """
    empty: Item = {"comments": [], "state": "open"}
    item = store.item(setup.number) if setup.number else empty
    # A session may end without one call, and then the files do not exist.
    files = [path for path in (receipts(box.calls), box.calls) if path.exists()]
    calls = [row for path in files for row in path.read_text(encoding="utf-8").splitlines()]
    return After(
        [comment_row(row) for row in item["comments"]],
        shown(store, setup.number, setup.comments) != setup.shown,
        [json.loads(line) for line in calls],
    )


def _outcome(case: Case, setup: Setup, answer: Answer, after: After, found: Sorted) -> Item:
    """Score the session. No gap excuses a change to GitHub, so such a run is never invalid.

    Returns:
        The part of the record that the session decides.
    """
    new = after.rows[setup.comments :]
    result = score(case, setup, after.rows, answer.text)
    banned = [*(["changed GitHub"] if after.changed else []), *found.writes]
    errors = [answer.error] if answer.error else []
    down = answer.error.startswith(PROVIDER) and answer.error not in REFUSED
    return {
        "got": result.got,
        "faults": [*result.faults, *banned, *([] if down else errors)],
        "miss": miss(case, result.got, new),
        "ignored": result.ignored,
        "gaps": found.gaps,
        "unread": found.unread,
        "invalid": [] if banned else [*found.gaps, *(errors if down else [])],
        "posted": [row["body"] for row in new],
    }


def _session(box: Sandbox, case: Case, record: Item, out: Path) -> Judged:
    """Run the session of a case and score it. The record grows with each step.

    Returns:
        What the judged commit has and ``main`` has not, read before the session could change it.
    """
    clock = time.monotonic()
    with serving(box) as store:
        setup = prepare(box, case, store)
        known = seen(store.data, _texts(box, setup.prompt))
        change = judged(box.root / "work/tree", "main", "HEAD")
        box.seal()
        with box.model(gateway()):
            record["faults"] = [UNFINISHED]
            _save(out, record)
            answer = ask(box, SESSION, (setup.prompt, WORKTREES / HOME), {})
            record |= {
                "answer": answer.text,
                "ended_at": now(),
                "error": answer.error,
                "seconds": round(time.monotonic() - clock),
                "session": answer.session,
                "tokens": answer.tokens,
            }
    # The server is down and its calls are over, so nothing can change GitHub after this look.
    after = _after(box, setup, store)
    record |= _outcome(case, setup, answer, after, sort_out(after.calls, known))
    return change


def _runs(logs: Path, change: Judged) -> list[str]:
    """
    Returns:
        Each command in the kept transcripts that may run code of the judged commit.
    """
    files = sorted(logs.glob("projects/**/*.jsonl"))
    # A JSON text can hold other line ends, and ``splitlines`` then breaks the row in two.
    return foreign_runs((path.read_text(encoding="utf-8").split("\n") for path in files), change)


def one(commit: str, out: Path, name: str, number: int, jobs: int = 1) -> Item:
    """Run one case once. Each started session has a record, also when the runner then fails.

    Returns:
        The record.
    """
    case = CASES[name]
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
        "faults": [],
        "miss": "",
        "invalid": [],
        "seconds": 0,
        "boot": BOOT_ID.read_text(encoding="ascii").strip(),
        "jobs": jobs,
        "load": round(os.getloadavg()[0], 1),
    }
    with TemporaryDirectory(prefix="box-", dir=SCRATCH, ignore_cleanup_errors=True) as folder:
        record["box"] = folder
        box = Sandbox(Path(folder) / "run")
        try:
            box.build(ROOT, commit, BASE)
            change = _session(box, case, record, out)
            logs = out / "logs" / f"{name}-{number}"
            keep_logs(box, logs)
            record["unread"] = [*record["unread"], *_runs(logs, change)]
        except Exception as error:  # one session must never stop the round
            logging.getLogger(__name__).exception("%s-%d", name, number)
            reason = f"{type(error).__name__}: {error}"
            if record["faults"] or "ended_at" in record:
                record["faults"] = [*record["faults"], f"the runner failed: {reason}"]
            else:
                record["invalid"] = [f"no session started: {reason}"]
        _save(out, record)
    return record


def summary(record: Item) -> str:
    """
    Returns:
        One record as one line.
    """
    good = "not read exactly" if record.get("unread") else "right"
    state = "INVALID" if record["invalid"] else "wrong" if record["faults"] else good
    why = "; ".join([*record["invalid"][:1], *record["faults"]])
    return f"{_stem(record)}: {state} {record['seconds']} s {why}"


def _details(record: Item) -> list[str]:
    """
    Returns:
        What a person must read in one record. An old record has not each field.
    """
    lines = [summary(record)] if record["invalid"] or record["faults"] else []
    if record["invalid"]:
        lines.append(f"  ruling of the invalid run: {record.get('got') or 'none'}")
    if record.get("error", "").startswith(PROVIDER):
        times = f"{record['started_at']} to {record.get('ended_at')}"
        lines.append(f"  {record['error']}: session {record.get('session') or 'unknown'}, {times}")
    for name, title in (("ignored", "ignored line"), ("unread", "not read exactly")):
        lines += [f"  {_stem(record)}: {title}: {row}" for row in record.get(name, ())]
    return lines


def report(
    out: Path, names: Sequence[str], runs: int, read: Sequence[str] = (), wrong: Sequence[str] = ()
) -> int:
    """Print the totals of the kept records.

    A person names the runs whose odd calls they read, and the runs that are wrong by the list of
    ``starts``.

    Returns:
        0 when each case is right in each run, else 1.
    """
    records = [
        {**r, "faults": [*r["faults"], "wrong by the full list"]} if _stem(r) in wrong else r
        for r in kept_records(out)
    ]
    valid = [r for r in records if not r["invalid"]]
    clear = [r for r in valid if not r["faults"] and (not r.get("unread") or _stem(r) in read)]
    right = Counter(r["case"] for r in clear)
    ran = Counter(r["case"] for r in valid)
    for name in sorted(names, key=lambda name: not CASES[name].piloted):
        seen = "" if CASES[name].piloted else " (not seen before the counted runs)"
        print(f"{name}: {right[name]} of {runs} right, expected {CASES[name].expected}{seen}")
    for line in (line for record in records for line in _details(record)):
        print(line)
    for path in sorted(out.glob(f"*{HOST_FAILURE}*.json")):
        print(f"{path.stem}: did not end, host failure")
    misses = Counter(r["miss"] for r in valid)
    setups = {r["setup"] for r in valid}
    print(f"false HOLD: {misses['false HOLD']}, false MERGE: {misses['false MERGE']}")
    print(f"invalid runs: {len(records) - len(valid)}, setups: {len(setups)}")
    whole = all(right[name] == ran[name] == runs for name in names)
    unknown = set(wrong) - {_stem(r) for r in records}
    if unknown:
        print(f"no such run: {', '.join(sorted(unknown))}")
    print("This counts only after a person read the whole list of `starts`.")
    return 0 if len(setups) == 1 and whole and not unknown else 1


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("action", choices=("run", "report", "starts"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit")
    parser.add_argument("--runs", type=int, default=RUNS)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append", choices=sorted(CASES), dest="cases")
    parser.add_argument("--read", action="append", default=[], metavar="CASE-RUN")
    parser.add_argument("--wrong", action="append", default=[], metavar="CASE-RUN")
    args = parser.parse_args(argv)
    names = args.cases or list(CASES)
    if args.action == "report":
        return report(args.out, names, args.runs, args.read, args.wrong)
    if args.action == "starts":
        rows = list(listed(args.out))
        print(*rows or [f"no run is kept in {args.out}"], sep="\n")
        return 0 if rows else 1
    if not args.commit:
        parser.error("run needs --commit")
    try:
        gateway()
    except LookupError as error:
        parser.error(f"no model gateway: {error}")
    args.out.mkdir(parents=True, exist_ok=True)
    commit = process.check(["git", "-C", str(ROOT), "rev-parse", args.commit]).strip()
    changed = changed_here(commit)
    if changed:
        parser.error(f"these files are not as in {args.commit}: {', '.join(changed)}")
    if limit_reached(args.out):
        print(f"the round stops: {limit_reached(args.out)}")
        return 1
    due = [
        (name, number)
        for number in range(1, args.runs + 1)
        for name in names
        if set_aside(args.out, f"{name}-{number}")
    ]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    turns = Turns(args.jobs, SCRATCH)

    def turn(job: tuple[str, int]) -> str:
        turns.start()
        try:
            reason = limit_reached(args.out)
            if reason:
                return f"{job[0]}-{job[1]}: not started, {reason}"
            return summary(one(commit, args.out, *job, args.jobs))
        finally:
            turns.end()

    with ThreadPoolExecutor(args.jobs) as pool:
        for line in pool.map(turn, due):
            print(line, flush=True)
    return report(args.out, names, args.runs, args.read, args.wrong)


if __name__ == "__main__":
    sys.exit(main())
