#!/usr/bin/env python3
"""Keep a debug record that only observed evidence can complete.

The script runs the reproduction itself, so the record holds what happened and
not what someone says happened. A prediction must exist before its experiment,
and the fix counts only when the same command went from red to green.

    debug_record.py start --expected T --actual T (--signature REGEX | --hang)
    debug_record.py run --as before|experiment|after [--count N] [--timeout S] -- CMD...
    debug_record.py observe --as KIND --source WHERE --saw T --symptom present|absent
    debug_record.py hypothesis --claim T --if-true T --if-false T
    debug_record.py resolve --id H1 --verdict confirmed|refuted --run R2
    debug_record.py cause --claim T --hypothesis H1 --evidence PATH:LINE|commit:SHA|run:R2 ...
    debug_record.py fix --change T (--test PATH | --no-test WHY) [--outside-tree WHY]
    debug_record.py check --gate cause|done

Every command takes --record PATH. The default is
.project-toolkit/scratch/debug/record.json in the repository root.

Exit codes (ADR-035):
    0  the step is recorded, or the gate holds
    1  the evidence does not hold: no reproduction, a red `after` run, or gate gaps
    2  usage, an unreadable record, or a command that cannot start
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, _HERE)
try:
    import debug_rules as rules
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_EVIDENCE = 1
EXIT_USAGE = 2

DEFAULT_RECORD = Path(".project-toolkit/scratch/debug/record.json")
DEFAULT_COUNT = 3
MAX_COUNT = 1000
DEFAULT_TIMEOUT = 300.0
GIT_TIMEOUT = 60
TAIL_LINES = 30
TAIL_CHARS = 3000
RECORD_KEYS = ("symptom", "runs", "hypotheses", "cause", "fix", "seq")


class RecordError(Exception):
    """The request or the record cannot be used."""


def _git(root: Path, *args: str) -> bytes | None:
    """Return git's stdout, or None when git is absent or refuses."""
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, check=False, timeout=GIT_TIMEOUT
        )
    except subprocess.TimeoutExpired:
        raise RecordError(f"git {args[0]} did not finish in {GIT_TIMEOUT} seconds") from None
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def repo_root(cwd: Path) -> Path:
    top = _git(cwd, "rev-parse", "--show-toplevel")
    return Path(os.fsdecode(top).rstrip("\n")) if top else cwd


def tree_fingerprint(root: Path, record_path: Path) -> str:
    """Hash HEAD, the diff, and untracked files. Empty outside a git repository."""
    head = _git(root, "rev-parse", "HEAD")
    diff = _git(root, "diff", "HEAD", "--binary")
    others = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if head is None or diff is None or others is None:
        return ""
    digest = hashlib.sha256(head + diff)
    for name in sorted(filter(None, others.split(b"\0"))):
        path = root / os.fsdecode(name)
        # Bytecode changes on every run, so it would make each tree look new.
        if path.resolve() == record_path.resolve() or "__pycache__" in path.parts:
            continue
        digest.update(name)
        with contextlib.suppress(OSError):
            digest.update(path.read_bytes())
    return digest.hexdigest()


def load(path: Path) -> dict[str, Any]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RecordError(f"no record at {path}: run `start` first") from None
    except (OSError, ValueError) as error:
        raise RecordError(f"cannot read {path}: {error}") from error
    if not isinstance(record, dict) or any(key not in record for key in RECORD_KEYS):
        raise RecordError(f"{path} is not a debug record")
    return record


def save(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)


def _next_seq(record: dict[str, Any]) -> int:
    record["seq"] += 1
    return int(record["seq"])


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Kill the command and its children, so a hang leaves nothing behind."""
    if os.name == "posix":
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    else:
        process.kill()
    process.wait()


def run_once(argv: list[str], timeout: float) -> tuple[int | None, str]:
    """Run one command. The exit code is None when it hit the timeout."""
    # A file, not a pipe: a grandchild that keeps a pipe open would block the read.
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=os.name == "posix",
            )
        except (OSError, ValueError) as error:
            raise RecordError(f"cannot start {argv[0]!r}: {error}") from error
        code: int | None
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _stop(process)
            code = None
        except BaseException:
            _stop(process)
            raise
        output.seek(0)
        return code, output.read().decode("utf-8", errors="replace")


def _tail(text: str) -> str:
    return "\n".join(text.splitlines()[-TAIL_LINES:])[-TAIL_CHARS:]


def _shows_symptom(symptom: dict[str, Any], code: int | None, text: str) -> bool:
    if symptom["hang"]:
        return code is None
    return re.search(symptom["signature"], text, re.MULTILINE) is not None


def cmd_start(args: argparse.Namespace, _root: Path) -> int:
    if args.record.exists():
        raise RecordError(f"{args.record} exists: move it, or pass --record for another bug")
    if args.signature is not None:
        try:
            matches_empty = re.compile(args.signature, re.MULTILINE).search("") is not None
        except re.error as error:
            raise RecordError(f"--signature is not a valid pattern: {error}") from error
        if matches_empty:
            raise RecordError("--signature matches empty output, so it cannot identify the symptom")
    record = {
        "symptom": {
            "expected": args.expected,
            "actual": args.actual,
            "signature": args.signature,
            "hang": args.hang,
        },
        "runs": [],
        "hypotheses": [],
        "cause": None,
        "fix": None,
        "seq": 0,
    }
    save(args.record, record)
    print(f"RECORD: {args.record}")
    return EXIT_OK


def cmd_run(args: argparse.Namespace, root: Path) -> int:
    record = load(args.record)
    if not args.argv:
        raise RecordError("give the command after `--`")
    tree = tree_fingerprint(root, args.record)
    codes: list[int | None] = []
    hits = 0
    shown = ""
    for _ in range(args.count):
        code, text = run_once(args.argv, args.timeout)
        codes.append(code)
        hit = _shows_symptom(record["symptom"], code, text)
        hits += hit
        if hit or not shown:
            shown = _tail(text)
    entry = {
        "id": f"R{len(record['runs']) + 1}",
        "seq": _next_seq(record),
        "as": args.kind,
        "argv": args.argv,
        "cwd": str(Path.cwd()),
        "count": args.count,
        "hits": hits,
        "exit_codes": codes,
        "tail": shown,
        "tree": tree,
        "manual": False,
    }
    record["runs"].append(entry)
    save(args.record, record)
    print(shown)
    seen = sorted({"timeout" if code is None else str(code) for code in codes})
    print(f"RUN: {entry['id']} {args.kind}")
    print(f"SYMPTOM: {hits} of {args.count} runs")
    print(f"EXIT_CODES: {' '.join(seen)}")
    if args.kind == rules.BEFORE and hits == 0:
        print("GAP: the symptom did not show, so this is not a reproduction")
        return EXIT_EVIDENCE
    if args.kind == rules.AFTER and (hits or any(code != 0 for code in codes)):
        print("GAP: the check is still red after the fix")
        return EXIT_EVIDENCE
    return EXIT_OK


def cmd_observe(args: argparse.Namespace, root: Path) -> int:
    record = load(args.record)
    entry = {
        "id": f"R{len(record['runs']) + 1}",
        "seq": _next_seq(record),
        "as": args.kind,
        "argv": ["observe", args.source],
        "cwd": str(Path.cwd()),
        "count": 1,
        "hits": int(args.symptom == "present"),
        "exit_codes": [0],
        "tail": args.saw,
        "tree": tree_fingerprint(root, args.record),
        "manual": True,
    }
    record["runs"].append(entry)
    save(args.record, record)
    print(f"RUN: {entry['id']} {args.kind} (typed, not run)")
    return EXIT_OK


def cmd_hypothesis(args: argparse.Namespace, _root: Path) -> int:
    record = load(args.record)
    if args.if_true.strip().casefold() == args.if_false.strip().casefold():
        raise RecordError(
            "--if-true and --if-false are the same, so no result can refute the claim"
        )
    entry = {
        "id": f"H{len(record['hypotheses']) + 1}",
        "seq": _next_seq(record),
        "claim": args.claim,
        "if_true": args.if_true,
        "if_false": args.if_false,
        "verdict": "open",
        "run": None,
    }
    record["hypotheses"].append(entry)
    save(args.record, record)
    print(f"HYPOTHESIS: {entry['id']} open")
    return EXIT_OK


def _find(items: list[dict[str, Any]], wanted: str) -> dict[str, Any]:
    for item in items:
        if item["id"] == wanted:
            return item
    raise RecordError(f"no {wanted} in the record")


def cmd_resolve(args: argparse.Namespace, _root: Path) -> int:
    record = load(args.record)
    hypothesis = _find(record["hypotheses"], args.id)
    run = _find(record["runs"], args.run)
    if run["as"] != rules.EXPERIMENT:
        raise RecordError(f"{args.run} is a `{run['as']}` run: cite an experiment")
    if run["seq"] < hypothesis["seq"]:
        print(f"GAP: {args.run} ran before {args.id} was stated, so it tests no prediction")
        return EXIT_EVIDENCE
    hypothesis["verdict"] = args.verdict
    hypothesis["run"] = args.run
    save(args.record, record)
    print(f"HYPOTHESIS: {args.id} {args.verdict} by {args.run}")
    return EXIT_OK


def _check_evidence(item: str, root: Path, record: dict[str, Any]) -> None:
    """Raise RecordError unless the citation points at something that exists."""
    kind, _, value = item.partition(":")
    if kind == "run":
        _find(record["runs"], value)
        return
    if kind == "commit":
        if not re.fullmatch(r"[0-9a-fA-F]{7,64}", value):
            raise RecordError(f"{item}: give 7 or more hex digits of the commit")
        if _git(root, "cat-file", "-e", f"{value}^{{commit}}") is None:
            raise RecordError(f"{item}: git has no such commit")
        return
    name, _, line = item.rpartition(":")
    if not name or not line.isdecimal():
        raise RecordError(f"{item}: use PATH:LINE, commit:SHA, or run:ID")
    try:
        total = len((root / name).read_bytes().splitlines())
    except OSError as error:
        raise RecordError(f"{item}: cannot read the file: {error}") from error
    if not 1 <= int(line) <= total:
        raise RecordError(f"{item}: the file has {total} lines")


def cmd_cause(args: argparse.Namespace, root: Path) -> int:
    record = load(args.record)
    _find(record["hypotheses"], args.hypothesis)
    for item in args.evidence:
        _check_evidence(item, root, record)
    record["cause"] = {
        "seq": _next_seq(record),
        "claim": args.claim,
        "hypothesis": args.hypothesis,
        "evidence": args.evidence,
    }
    save(args.record, record)
    return _report(record, "cause")


def cmd_fix(args: argparse.Namespace, root: Path) -> int:
    record = load(args.record)
    if rules.cause_gaps(record):
        return _report(record, "cause")
    if args.test is not None and not (root / args.test).exists():
        raise RecordError(f"--test {args.test}: no such path in {root}")
    record["fix"] = {
        "seq": _next_seq(record),
        "change": args.change,
        "test": args.test,
        "no_test": args.no_test,
        "outside_tree": args.outside_tree,
    }
    save(args.record, record)
    print("FIX: recorded. Run the reproduction again with `run --as after`.")
    return EXIT_OK


def _report(record: dict[str, Any], gate: str) -> int:
    gaps = rules.cause_gaps(record) if gate == "cause" else rules.done_gaps(record)
    print(f"GATE: {gate}")
    for gap in gaps:
        print(f"GAP: {gap}")
    if gaps:
        print("VERDICT: UNPROVEN")
        return EXIT_EVIDENCE
    print(f"VERDICT: {'ATTESTED' if rules.is_attested(record, gate) else 'PROVEN'}")
    return EXIT_OK


def cmd_check(args: argparse.Namespace, _root: Path) -> int:
    return _report(load(args.record), args.gate)


def _text(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def _count(value: str) -> int:
    number = int(value)
    if not 1 <= number <= MAX_COUNT:
        raise argparse.ArgumentTypeError(f"must be 1 to {MAX_COUNT}")
    return number


def _seconds(value: str) -> float:
    number = float(value)
    if not 0 < number < float("inf"):
        raise argparse.ArgumentTypeError("must be a positive number of seconds")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler: Any) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("--record", type=Path)
        sub.set_defaults(handler=handler)
        return sub

    kinds = (rules.BEFORE, rules.EXPERIMENT, rules.AFTER)

    start = add("start", cmd_start)
    start.add_argument("--expected", type=_text, required=True)
    start.add_argument("--actual", type=_text, required=True)
    sign = start.add_mutually_exclusive_group(required=True)
    sign.add_argument("--signature", type=_text, help="pattern only the symptom prints")
    sign.add_argument("--hang", action="store_true", help="the symptom is a timeout")

    run = add("run", cmd_run)
    run.add_argument("--as", dest="kind", choices=kinds, required=True)
    run.add_argument("--count", type=_count, default=DEFAULT_COUNT)
    run.add_argument("--timeout", type=_seconds, default=DEFAULT_TIMEOUT)

    observe = add("observe", cmd_observe)
    observe.add_argument("--as", dest="kind", choices=kinds, required=True)
    observe.add_argument("--source", type=_text, required=True)
    observe.add_argument("--saw", type=_text, required=True)
    observe.add_argument("--symptom", choices=("present", "absent"), required=True)

    hypothesis = add("hypothesis", cmd_hypothesis)
    hypothesis.add_argument("--claim", type=_text, required=True)
    hypothesis.add_argument("--if-true", type=_text, required=True)
    hypothesis.add_argument("--if-false", type=_text, required=True)

    resolve = add("resolve", cmd_resolve)
    resolve.add_argument("--id", required=True)
    resolve.add_argument("--verdict", choices=(rules.CONFIRMED, "refuted"), required=True)
    resolve.add_argument("--run", required=True)

    cause = add("cause", cmd_cause)
    cause.add_argument("--claim", type=_text, required=True)
    cause.add_argument("--hypothesis", required=True)
    cause.add_argument("--evidence", nargs="+", required=True)

    fix = add("fix", cmd_fix)
    fix.add_argument("--change", type=_text, required=True)
    test = fix.add_mutually_exclusive_group(required=True)
    test.add_argument("--test", type=_text)
    test.add_argument("--no-test", type=_text)
    fix.add_argument("--outside-tree", type=_text)

    check = add("check", cmd_check)
    check.add_argument("--gate", choices=("cause", "done"), required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    # Split by hand: the command may hold its own `--` and flags that look like ours.
    command: list[str] = []
    if "--" in words:
        cut = words.index("--")
        words, command = words[:cut], words[cut + 1 :]
    parser = build_parser()
    args = parser.parse_args(words)
    if command and args.command != "run":
        parser.error("only `run` takes a command after `--`")
    args.argv = command
    root = repo_root(Path.cwd())
    args.record = (args.record or root / DEFAULT_RECORD).absolute()
    try:
        return int(args.handler(args, root))
    except (RecordError, OSError) as error:
        print(f"debug_record: {error}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
