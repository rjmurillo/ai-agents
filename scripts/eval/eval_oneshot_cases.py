#!/usr/bin/env python3
r"""One-shot implementation cases built from accepted review findings (issue #8331).

Can a model, run cold, write a change once without the defect a reviewer later
caught in it? ``admit`` reads findings out of a mined dump and ``label`` classes
them; both write review text only where you point them, outside the repository.
``build`` turns the findings into frozen cases and spends no model call. ``run``
sends each ready case to a model in a sandbox with no network and grades it with
the hidden tests. ``report`` decides which cases count and prints the rates.
``--check`` compares the committed summary.

Usage:
    uv run python scripts/eval/eval_oneshot_cases.py admit --dump D --out A
    uv run python scripts/eval/eval_oneshot_cases.py label --admitted A \
        --labels L --findings F --model M
    uv run python scripts/eval/eval_oneshot_cases.py build --findings F --venv V
    uv run python scripts/eval/eval_oneshot_cases.py run --model M --venv V --out runs/R.jsonl
    uv run python scripts/eval/eval_oneshot_cases.py report [--check]

Exit codes:
    0  ok
    1  --check found a difference
    2  config error (unreadable input, bad arguments, no sandbox)
    3  a live call failed, or a run left a case with no result or past the cost cap
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.oneshot_cases import intake, report
from scripts.oneshot_cases.build import READY, RETRY, build_case
from scripts.oneshot_cases.plan import Candidate, load_candidates
from scripts.oneshot_cases.rules import NO_RESULT
from scripts.oneshot_cases.sandbox import open_gateway, python_root
from scripts.oneshot_cases.solve import Solver, run_case

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

    from scripts.oneshot_cases.rules import Record

    Rows = list[Record]

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = REPO_ROOT / "evals" / "oneshot-cases"
CORPUS = "corpus.jsonl"
SUMMARY = "summary.json"
REVIEWER = REPO_ROOT / "evals/code-review-catch-rate/results" / "2026-11-10-claude-sonnet-5.json"
IGNORED = REPO_ROOT / ".project-toolkit" / "scratch"
EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_CONFIG = 2
EXIT_NO_RESULT = 3


class PathError(ValueError):
    """A path that must not hold what the command writes."""

    def __init__(self, path: Path) -> None:
        super().__init__(f"{path} is inside the repository, and the rows hold review text")


def say(told: Record) -> None:
    """Print one JSON line."""
    sys.stdout.write(json.dumps(told) + "\n")


def read_rows(path: Path) -> Rows:
    """
    Returns:
        The objects of a JSONL file.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def render_rows(rows: Iterable[Record]) -> str:
    """
    Returns:
        The rows as JSONL text.
    """
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def each_done(jobs: Sequence[Callable[[], Rows]], workers: int, out: Path) -> Rows:
    """
    Returns:
        The rows of all jobs. Each result is written as it lands. A job that breaks
        does not stop the others, and its error is raised when they are done.
    """
    made: Rows = []
    broken: list[BaseException] = []
    with ThreadPoolExecutor(workers) as pool, out.open("a", encoding="utf-8") as sink:
        for future in as_completed([pool.submit(job) for job in jobs]):
            error = future.exception()
            if error is not None:
                broken.append(error)
                continue
            rows = future.result()
            made += rows
            sink.write(render_rows(rows))
            sink.flush()
    if broken:
        raise broken[0]
    return made


def render_summary(summary: Record) -> str:
    """
    Returns:
        The summary as JSON with one line per top-level key.
    """
    lines = [f" {json.dumps(key)}: {json.dumps(value)}" for key, value in summary.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def case_of(row: Record) -> Candidate:
    """
    Returns:
        The candidate a corpus row was built from.
    """
    classes = (row["defect_class"],) if row.get("defect_class") else ()
    return Candidate(
        row["pr"], row["commit"], row["merge_base"], row["fix"], tuple(row["findings"]), classes
    )


def outside_repo(path: Path) -> Path:
    """
    Returns:
        The path, unless review text there could be committed.

    Raises:
        PathError: The path is in the repository and git does not ignore it.
    """
    home = path.resolve()
    if home.is_relative_to(REPO_ROOT) and not home.is_relative_to(IGNORED):
        raise PathError(path)
    return path


def admit(args: argparse.Namespace) -> int:
    """
    Returns:
        The exit code after writing the admitted findings of a dump.
    """
    dump = json.loads(args.dump.read_text(encoding="utf-8"))
    rows, funnel = intake.admit(dump, args.last_pr, intake.git_run)
    outside_repo(args.out).write_text(render_rows(rows), encoding="utf-8")
    say(funnel)
    return EXIT_OK


def label(args: argparse.Namespace) -> int:
    """
    Returns:
        The exit code after classing the findings that have no label.
    """
    admitted = read_rows(args.admitted)
    paths = [intake.feedback.PRIOR_LABELS, outside_repo(args.labels)]
    labels = intake.feedback.load_labels(paths)
    known = {url for url, row in labels.items() if row.get("defect_class")}
    todo = [row for row in admitted if row["merged"] and row["url"] not in known]
    batches = [todo[at : at + intake.BATCH] for at in range(0, len(todo), intake.BATCH)]
    costs: list[float] = []
    failed: list[str] = []

    def job(batch: Rows) -> Rows:
        try:
            rows, cost = intake.label_batch(batch, args.model)
        except intake.LabelError as exc:
            failed.append(str(exc))
            return []
        costs.append(cost)
        return rows

    each_done([partial(job, batch) for batch in batches], args.workers, args.labels)
    rows = intake.finding_rows(admitted, intake.feedback.load_labels(paths))
    outside_repo(args.findings).write_text(render_rows(rows), encoding="utf-8")
    unlabeled = sum(row["merged"] and row["defect_class"] is None for row in rows)
    say({"unlabeled": unlabeled, "cost_usd": round(sum(costs), 2), "failed": failed})
    return EXIT_NO_RESULT if unlabeled else EXIT_OK


def build(args: argparse.Namespace) -> int:
    """
    Returns:
        The exit code after judging every candidate that has no row yet.
    """
    out = args.dir / CORPUS
    old = read_rows(out) if out.exists() else []
    known = {r["fix"] for r in old if not (args.retry and r["status"] in RETRY)}
    todo = [c for c in load_candidates(read_rows(args.findings)) if c.fix not in known]
    args.dir.mkdir(parents=True, exist_ok=True)
    python_root(args.venv)  # refuse a bad mount once, not as a row per candidate
    with tempfile.TemporaryDirectory(prefix="oneshot-", dir=args.scratch) as scratch:
        jobs = [
            lambda c=case: [build_case(REPO_ROOT, args.venv, c, Path(scratch) / c.fix)]
            for case in todo
        ]
        each_done(jobs, args.workers, out)
    latest = {row["fix"]: row for row in read_rows(out)}
    rows = sorted(latest.values(), key=itemgetter("pr", "fix"))
    whole = out.with_suffix(".tmp")
    whole.write_text(render_rows(rows), encoding="utf-8")
    whole.replace(out)  # a stop during the write must not lose a frozen grader
    say({"candidates": len(rows), "ready": sum(r["status"] == READY for r in rows)})
    return EXIT_OK


def run(args: argparse.Namespace) -> int:
    """
    Returns:
        The exit code after running a model on the cases it has not seen.
    """
    out = args.dir / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    ran = read_rows(out) if out.exists() else []
    seen = {(row["id"], row["grader"]) for row in ran if row["model"] == args.model}
    ids = args.ids.read_text(encoding="utf-8").split() if args.ids else None
    picked = report.select_cases(read_rows(args.dir / CORPUS), args.split, args.per_pr, ids)
    todo = [row for row in picked if (row["id"], row["grader"]) not in seen][: args.limit]
    say({"cases": len(todo), "already_run": len(seen), "model": args.model})
    if args.dry_run or not todo:
        return EXIT_OK
    python_root(args.venv)
    with tempfile.TemporaryDirectory(prefix="oneshot-", dir=args.scratch) as scratch:
        root = Path(scratch)
        with open_gateway(os.environ, root / "gateway.sock") as gateway:
            solver = Solver(REPO_ROOT, args.venv, gateway, args.model)
            spent: list[float] = []

            def job(row: Record) -> Rows:
                if sum(spent) >= args.max_cost_usd:
                    return []
                rows = run_case(solver, case_of(row), row, root / row["id"], args.attempts)
                spent.extend(float(r.get("cost_usd") or 0) for r in rows)
                return rows

            made = each_done([partial(job, row) for row in todo], args.workers, out)
    missing = [row["id"] for row in made if row["verdict"] == NO_RESULT]
    skipped = len(todo) - len({row["id"] for row in made})
    told = {"attempts": len(made), "cost_usd": round(sum(spent), 2)}
    say({**told, "no_result": missing, "over_cost_cap": skipped})
    return EXIT_NO_RESULT if missing or skipped else EXIT_OK


def reviewer_rates() -> dict[str, Record]:
    """
    Returns:
        The measured catch rate of the repository's reviewer, per class and overall.
    """
    aggregate = json.loads(REVIEWER.read_text(encoding="utf-8"))["aggregate"]
    return {**aggregate["by_class"], "all": aggregate["caught_top5"]}


def summarize(args: argparse.Namespace) -> int:
    """
    Returns:
        The exit code after writing or checking the summary.
    """
    files = sorted((args.dir / "runs").glob("*.jsonl"), key=lambda path: path.stem)
    runs = {path.stem: read_rows(path) for path in files}
    summary = report.summarize(read_rows(args.dir / CORPUS), runs, reviewer_rates())
    text = render_summary(summary)
    target = args.dir / SUMMARY
    if args.check:
        same = target.exists() and target.read_text(encoding="utf-8") == text
        say({"matches": same})
        return EXIT_OK if same else EXIT_DRIFT
    target.write_text(text, encoding="utf-8")
    sys.stdout.write(report.render_tables(summary) + "\n")
    return EXIT_OK


def positive(text: str) -> int:
    """
    Returns:
        A whole number of 1 or more.

    Raises:
        argparse.ArgumentTypeError: The value is below 1.
    """
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(text + " is not 1 or more")
    return value


def budget(text: str) -> float:
    """
    Returns:
        An amount above zero.

    Raises:
        argparse.ArgumentTypeError: The value is not above zero.
    """
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(text + " is not above 0")
    return value


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """
    Returns:
        The parsed arguments, with the handler in ``call``.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, default=CORPUS_DIR, help="corpus directory")
    commands = parser.add_subparsers(dest="command", required=True)
    live = argparse.ArgumentParser(add_help=False)
    live.add_argument("--venv", type=Path, required=True, help="environment without this project")
    live.add_argument("--scratch", type=Path, help="parent for temporary trees")
    live.add_argument("--workers", type=positive, default=8)
    taken = commands.add_parser("admit", help="read findings out of a mined dump")
    taken.add_argument("--dump", type=Path, required=True, help="dump from the review miner")
    taken.add_argument("--out", type=Path, required=True, help="admitted rows, with review text")
    taken.add_argument("--last-pr", type=int, default=sys.maxsize)
    taken.set_defaults(call=admit)
    named = commands.add_parser("label", help="class the findings that have no label")
    for flag in ("--admitted", "--labels", "--findings"):
        named.add_argument(flag, type=Path, required=True)
    named.add_argument("--model", required=True)
    named.add_argument("--workers", type=positive, default=8)
    named.set_defaults(call=label)
    made = commands.add_parser("build", parents=[live], help="screen findings into cases")
    made.add_argument("--findings", type=Path, required=True, help="admitted findings, JSONL")
    made.add_argument("--retry", action="store_true", help="rerun rows a busy machine can spoil")
    made.set_defaults(call=build)
    ran = commands.add_parser("run", parents=[live], help="run a model on ready cases")
    ran.add_argument("--model", required=True)
    ran.add_argument("--out", type=Path, required=True, help="run file, relative to --dir")
    ran.add_argument("--split", choices=("derive", "heldout"))
    ran.add_argument("--per-pr", type=positive, default=1, help="cases per pull request")
    ran.add_argument("--ids", type=Path, help="run only the ids in this file")
    ran.add_argument("--limit", type=positive)
    ran.add_argument(
        "--max-cost-usd", type=budget, required=True, help="start no case past this, in this call"
    )
    ran.add_argument("--attempts", type=positive, default=1)
    ran.add_argument("--dry-run", action="store_true")
    ran.set_defaults(call=run)
    told = commands.add_parser("report", help="score the runs")
    told.add_argument("--check", action="store_true", help="compare, write nothing")
    told.set_defaults(call=summarize)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code of the chosen command.
    """
    args = parse_args(argv)
    if getattr(args, "venv", None) is not None:
        args.venv = args.venv.absolute()
    try:
        return int(args.call(args))
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        sys.stderr.write(f"error: {type(exc).__name__}: {exc}\n")
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
