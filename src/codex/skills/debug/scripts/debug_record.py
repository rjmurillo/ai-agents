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
`scratch/debug/record.json` under the artifact folder of the repository. A T, WHY, or
WHERE of @PATH reads the text from that file, so log text never passes a shell.

Exit codes (ADR-035):
    0  the step is recorded, or the gate holds
    1  the evidence does not hold: no reproduction, a red `after` run, or gate gaps
    2  usage, an unreadable record, a git failure, or a command that cannot start
"""

from __future__ import annotations

import argparse
import io
import re
import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import FrameType

_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, _HERE)
try:
    import debug_process as process
    import debug_rules as rules
    import debug_store as store
    import debug_tree as trees
    from debug_process import RefusedError
    from debug_store import Record
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_EVIDENCE = 1
EXIT_USAGE = 2

DEFAULT_COUNT = 3
MAX_COUNT = 1000
DEFAULT_TIMEOUT = 300.0

Handler = Callable[[argparse.Namespace, Path], int]


def _next_seq(record: Record) -> int:
    record["seq"] += 1
    return int(record["seq"])


def _find(items: list[Record], wanted: str) -> Record:
    for item in items:
        if item["id"] == wanted:
            return item
    message = f"no {wanted} in the record"
    raise RefusedError(message)


def _snapshot(args: argparse.Namespace, record: Record, root: Path) -> trees.Snapshot | None:
    # None means that the bug is not in a git repository.
    if record["base"] is None:
        return None
    files = trees.snapshot(root, record["base"])
    own = args.record.resolve()
    if own.is_relative_to(root.resolve()):
        files.pop(own.relative_to(root.resolve()).as_posix(), None)
    return files


def _check_signature(pattern: str) -> None:
    try:
        empty = re.compile(pattern, re.MULTILINE).search("")
    except re.error as error:
        message = f"--signature is not a valid pattern: {error}"
        raise RefusedError(message) from error
    if empty is not None:
        message = "--signature matches empty output, so it cannot identify the symptom"
        raise RefusedError(message)


def cmd_start(args: argparse.Namespace, root: Path) -> int:
    if args.record.exists():
        message = f"{args.record} exists: move it, or pass --record for another bug"
        raise RefusedError(message)
    if args.signature is not None:
        _check_signature(args.signature)
    record: Record = {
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
        "base": trees.base_commit(root) if trees.repo_root(root) else None,
        "ignored": [],
        "seq": 0,
    }
    store.save(args.record, record)
    print(f"RECORD: {args.record}")
    if record["base"] is None:
        print(f"NO_GIT: the verdict can be ATTESTED at most, because {trees.refusal(root)}")
    return EXIT_OK


def _shows_symptom(symptom: Record, code: int | None, text: str) -> bool:
    if symptom["hang"]:
        return code is None
    return re.search(symptom["signature"], text, re.MULTILINE) is not None


def _run_all(args: argparse.Namespace, symptom: Record) -> tuple[list[int | None], int, str]:
    codes: list[int | None] = []
    hits = 0
    shown, best = "", -1
    for _ in range(args.count):
        code, text = process.run_check(args.argv, args.timeout)
        codes.append(code)
        hit = _shows_symptom(symptom, code, text)
        # Keep the most telling output: the symptom, else another failure, else a clean run.
        rank = 2 if hit else int(code != 0)
        if rank > best:
            shown, best = process.tail(text), rank
        hits += hit
    return codes, hits, shown


def _verdict_of_run(kind: str, codes: list[int | None], hits: int) -> int:
    if kind == rules.BEFORE and not hits:
        print("GAP: the symptom did not show, so this is not a reproduction")
        return EXIT_EVIDENCE
    if kind == rules.AFTER and (hits or any(code != 0 for code in codes)):
        print("GAP: the check is still red after the fix")
        return EXIT_EVIDENCE
    return EXIT_OK


def cmd_run(args: argparse.Namespace, root: Path) -> int:
    if not args.argv:
        message = "give the command after `--`"
        raise RefusedError(message)
    record = store.load(args.record)
    # An experiment may run on a scratch copy, and no rule compares its code.
    compared = args.kind != rules.EXPERIMENT
    old = _snapshot(args, record, root) if compared else None
    codes, hits, shown = _run_all(args, record["symptom"])
    new, lost = None, None
    try:
        new = _snapshot(args, record, root) if compared else None
    except (RefusedError, OSError) as error:
        # The command can take minutes, so keep its result where no rule compares the code.
        lost = str(error).removeprefix("debug_record: ")
    # Load again: the command can take minutes, and another call may have written since.
    record = store.load(args.record)
    # A file the check itself writes is output, not a fix.
    written = [] if lost else sorted(trees.changed(old or {}, new or {}) - set(record["ignored"]))
    record["ignored"] += written
    entry = {
        "id": f"R{len(record['runs']) + 1}",
        "seq": _next_seq(record),
        "as": rules.EXPERIMENT if lost else args.kind,
        "argv": args.argv,
        "cwd": str(Path.cwd()),
        "timeout": args.timeout,
        "count": args.count,
        "hits": hits,
        "exit_codes": codes,
        "tail": shown,
        "code": new,
        "manual": False,
    }
    record["runs"].append(entry)
    store.save(args.record, record)
    seen = {str(code) for code in codes if code is not None}
    seen |= {"timeout"} if None in codes else set()
    print(f"{shown}\nRUN: {entry['id']} {entry['as']}\nSYMPTOM: {hits} of {args.count} runs")
    print(f"EXIT_CODES: {' '.join(sorted(seen))}")
    if lost:
        message = f"{entry['id']} is only an experiment: run `{args.kind}` again. {lost}"
        raise RefusedError(message)
    if written:
        print(
            f"NOT_COUNTED: {', '.join(written)} changed during the run, so an edit there is no fix"
        )
    return _verdict_of_run(args.kind, codes, hits)


def cmd_observe(args: argparse.Namespace, root: Path) -> int:
    record = store.load(args.record)
    entry = {
        "id": f"R{len(record['runs']) + 1}",
        "seq": _next_seq(record),
        "as": args.kind,
        "argv": ["observe", args.source],
        "cwd": str(Path.cwd()),
        "timeout": None,
        "count": 1,
        "hits": int(args.symptom == "present"),
        "exit_codes": [0],
        "tail": args.saw,
        "code": None if args.kind == rules.EXPERIMENT else _snapshot(args, record, root),
        "manual": True,
    }
    record["runs"].append(entry)
    store.save(args.record, record)
    print(f"RUN: {entry['id']} {args.kind} (typed, not run)")
    return EXIT_OK


def cmd_hypothesis(args: argparse.Namespace, _root: Path) -> int:
    record = store.load(args.record)
    if args.if_true.strip().casefold() == args.if_false.strip().casefold():
        message = "--if-true and --if-false are the same, so no result can refute the claim"
        raise RefusedError(message)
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
    store.save(args.record, record)
    print(f"HYPOTHESIS: {entry['id']} open")
    return EXIT_OK


def cmd_resolve(args: argparse.Namespace, _root: Path) -> int:
    record = store.load(args.record)
    hypothesis = _find(record["hypotheses"], args.id)
    run = _find(record["runs"], args.run)
    if run["as"] != rules.EXPERIMENT:
        message = f"{args.run} is a `{run['as']}` run: cite an experiment"
        raise RefusedError(message)
    if hypothesis["verdict"] != "open":
        message = f"{args.id} is already {hypothesis['verdict']}: state a new hypothesis"
        raise RefusedError(message)
    if run["seq"] < hypothesis["seq"]:
        print(f"GAP: {args.run} ran before {args.id} was stated, so it tests no prediction")
        return EXIT_EVIDENCE
    hypothesis["verdict"] = args.verdict
    hypothesis["run"] = args.run
    store.save(args.record, record)
    print(f"HYPOTHESIS: {args.id} {args.verdict} by {args.run}")
    return EXIT_OK


def _locate(name: str, root: Path) -> Path:
    # From the current folder first, then from the repository root.
    here = Path.cwd() / name
    return here if here.is_file() else root / name


def _line_problem(item: str, root: Path) -> str:
    name, _, line = item.rpartition(":")
    if not name or not line.isdecimal():
        return "use PATH:LINE, commit:SHA, or run:ID"
    try:
        total = len(_locate(name, root).read_bytes().splitlines())
    except OSError as error:
        return f"cannot read the file: {error}"
    return "" if 1 <= int(line) <= total else f"the file has {total} lines"


def _commit_problem(sha: str, root: Path) -> str:
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", sha):
        return "give 7 or more hex digits of the commit"
    return "" if trees.has_commit(root, sha) else "git has no such commit"


def _check_evidence(item: str, root: Path, record: Record) -> None:
    kind, _, value = item.partition(":")
    problem = ""
    match kind:
        case "run":
            _find(record["runs"], value)
        case "commit":
            problem = _commit_problem(value, root)
        case _:
            problem = _line_problem(item, root)
    if problem:
        message = f"{item}: {problem}"
        raise RefusedError(message)


def _report(record: Record, gate: str, gaps: list[str]) -> int:
    print(f"GATE: {gate}")
    for gap in gaps:
        print(f"GAP: {gap}")
    if gaps:
        print("VERDICT: UNPROVEN")
        return EXIT_EVIDENCE
    if gate == "done" and (files := rules.changed_files(record)):
        print(f"CHANGED: {', '.join(files)} between the red and the green run")
    typed = rules.typed_steps(record, gate)
    for reason in typed:
        print(f"TYPED: {reason}")
    print(f"VERDICT: {'ATTESTED' if typed else 'PROVEN'}")
    return EXIT_OK


def cmd_cause(args: argparse.Namespace, root: Path) -> int:
    record = store.load(args.record)
    _find(record["hypotheses"], args.hypothesis)
    for item in args.evidence:
        _check_evidence(item, root, record)
    record["cause"] = {
        "seq": _next_seq(record),
        "claim": args.claim,
        "hypothesis": args.hypothesis,
        "evidence": args.evidence,
    }
    store.save(args.record, record)
    return _report(record, "cause", rules.cause_gaps(record))


def cmd_fix(args: argparse.Namespace, root: Path) -> int:
    record = store.load(args.record)
    if gaps := rules.cause_gaps(record):
        return _report(record, "cause", gaps)
    # A test id such as tests/test_x.py::test_y names its file first.
    if args.test is not None and not _locate(args.test.split("::", 1)[0], root).is_file():
        message = f"--test {args.test}: no such file"
        raise RefusedError(message)
    record["fix"] = {
        "seq": _next_seq(record),
        "change": args.change,
        "test": args.test,
        "no_test": args.no_test,
        "outside_tree": args.outside_tree,
    }
    store.save(args.record, record)
    print("FIX: recorded. Run the reproduction again with `run --as after`.")
    return EXIT_OK


def cmd_check(args: argparse.Namespace, root: Path) -> int:
    record = store.load(args.record)
    if args.gate == "cause":
        return _report(record, "cause", rules.cause_gaps(record))
    return _report(record, "done", rules.done_gaps(record, _snapshot(args, record, root)))


def _text(value: str) -> str:
    message = "must not be empty"
    if value.startswith("@"):
        try:
            value = Path(value[1:]).read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            value, message = "", f"cannot read {value[1:]!r}: {error}"
    if not value.strip():
        raise argparse.ArgumentTypeError(message)
    return value.strip()


def _count(value: str) -> int:
    number = int(value)
    if not 1 <= number <= MAX_COUNT:
        message = f"must be 1 to {MAX_COUNT}"
        raise argparse.ArgumentTypeError(message)
    return number


def _seconds(value: str) -> float:
    number = float(value)
    if not 0 < number < float("inf"):
        message = "must be a positive number of seconds"
        raise argparse.ArgumentTypeError(message)
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, handler: Handler, *texts: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("--record", type=Path)
        for text in texts:
            sub.add_argument(text, type=_text, required=True)
        sub.set_defaults(handler=handler)
        return sub

    kinds = (rules.BEFORE, rules.EXPERIMENT, rules.AFTER)

    sign = add("start", cmd_start, "--expected", "--actual").add_mutually_exclusive_group(
        required=True
    )
    sign.add_argument("--signature", type=_text, help="pattern only the symptom prints")
    sign.add_argument("--hang", action="store_true", help="the symptom is a timeout")

    run = add("run", cmd_run)
    run.add_argument("--as", dest="kind", choices=kinds, required=True)
    run.add_argument("--count", type=_count, default=DEFAULT_COUNT)
    run.add_argument("--timeout", type=_seconds, default=DEFAULT_TIMEOUT)

    observe = add("observe", cmd_observe, "--source", "--saw")
    observe.add_argument("--as", dest="kind", choices=kinds, required=True)
    observe.add_argument("--symptom", choices=("present", "absent"), required=True)

    add("hypothesis", cmd_hypothesis, "--claim", "--if-true", "--if-false")

    resolve = add("resolve", cmd_resolve, "--id", "--run")
    resolve.add_argument("--verdict", choices=(rules.CONFIRMED, "refuted"), required=True)

    cause = add("cause", cmd_cause, "--claim", "--hypothesis")
    cause.add_argument("--evidence", nargs="+", required=True)

    fix = add("fix", cmd_fix, "--change")
    test = fix.add_mutually_exclusive_group(required=True)
    test.add_argument("--test", type=_text)
    test.add_argument("--no-test", type=_text)
    fix.add_argument("--outside-tree", type=_text)

    check = add("check", cmd_check)
    check.add_argument("--gate", choices=("cause", "done"), required=True)
    return parser


def _on_terminate(number: int, _frame: FrameType | None) -> None:
    # An exception, unlike the default action, lets the runner kill the command it started.
    raise SystemExit(128 + number)


def _parse(words: list[str]) -> argparse.Namespace:
    # Split by hand: the command may hold its own `--` and flags that look like ours.
    cut = words.index("--") if "--" in words else len(words)
    parser = build_parser()
    args = parser.parse_args(words[:cut])
    args.argv = words[cut + 1 :]
    if args.argv and args.command != "run":
        parser.error("only `run` takes a command after `--`")
    return args


def _default_record(command: str, root: Path) -> Path:
    path: Path = store.default_path(root)
    if command == "start":
        store.hide(path.parent)
    return path


def _dispatch(args: argparse.Namespace) -> int:
    root = trees.repo_root(Path.cwd()) or Path.cwd()
    args.record = (args.record or _default_record(args.command, root)).absolute()
    return int(args.handler(args, root))


def main(words: list[str]) -> int:
    args = _parse(words)
    try:
        return _dispatch(args)
    except KeyError as error:
        refusal = RefusedError(f"the record lacks {error}")
    except RefusedError as error:
        refusal = error
    except OSError as error:
        hint = "If the folder is read-only, pass --record PATH in one you can write"
        refusal = RefusedError(f"{error}. {hint}")
    print(refusal, file=sys.stderr)
    return EXIT_USAGE


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _on_terminate)
    # `nohup` ignores the hangup on purpose, so that choice stands.
    if process.POSIX and signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:
        signal.signal(signal.SIGHUP, _on_terminate)
    for stream in (sys.stdout, sys.stderr):
        # A console that cannot print a character of the output must not end the run.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:]))
