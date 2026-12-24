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
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _oneshot_cases_intake as intake  # noqa: E402
import _oneshot_cases_report as report  # noqa: E402
from _oneshot_cases_build import READY, RETRY, build_case  # noqa: E402
from _oneshot_cases_plan import Candidate, load_candidates  # noqa: E402
from _oneshot_cases_solve import Solver, run_case  # noqa: E402
from _oneshot_sandbox import SandboxError, open_gateway  # noqa: E402
from build_review_feedback_corpus import PRIOR_LABELS, git_run, load_labels  # noqa: E402

CORPUS_DIR = REPO_ROOT / "evals" / "oneshot-cases"
CORPUS = "corpus.jsonl"
SUMMARY = "summary.json"
REVIEWER = REPO_ROOT / "evals/code-review-catch-rate/results" / "2026-11-10-claude-sonnet-5.json"
EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_CONFIG = 2
EXIT_NO_RESULT = 3
Rows = list[dict[str, Any]]


def read_rows(path: Path) -> Rows:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def render_rows(rows: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def each_done(jobs: Sequence[Callable[[], Rows]], workers: int, out: Path) -> Rows:
    """Run jobs in parallel and append each result as it lands, so a stop loses nothing."""
    made: Rows = []
    with ThreadPoolExecutor(workers) as pool, out.open("a", encoding="utf-8") as sink:
        for future in as_completed([pool.submit(job) for job in jobs]):
            rows = future.result()
            made += rows
            sink.write(render_rows(rows))
            sink.flush()
    return made


def case_of(row: dict[str, Any]) -> Candidate:
    classes = (row["defect_class"],) if row.get("defect_class") else ()
    keys = ("pr", "commit", "merge_base", "fix")
    return Candidate(*(row[key] for key in keys), tuple(row["findings"]), classes)


def outside_repo(path: Path) -> Path:
    """Refuse a tracked home for review text. A path git ignores is fine."""
    ignored = path.resolve().is_relative_to(REPO_ROOT / ".project-toolkit" / "scratch")
    if path.resolve().is_relative_to(REPO_ROOT) and not ignored:
        raise ValueError(f"{path} is inside the repository, and the rows hold review text")
    return path


def admit(args: argparse.Namespace) -> int:
    dump = json.loads(args.dump.read_text(encoding="utf-8"))
    rows, funnel = intake.admit(dump, args.last_pr, git_run)
    outside_repo(args.out).write_text(render_rows(rows), encoding="utf-8")
    print(json.dumps(funnel))
    return EXIT_OK


def label(args: argparse.Namespace) -> int:
    admitted = read_rows(args.admitted)
    paths = [PRIOR_LABELS, outside_repo(args.labels)]
    known = load_labels(paths)
    todo = [r for r in admitted if r["merged"] and not known.get(r["url"], {}).get("defect_class")]
    batches = [todo[at : at + intake.BATCH] for at in range(0, len(todo), intake.BATCH)]
    costs: list[float] = []
    failed: list[str] = []

    def job(batch: Rows) -> Rows:
        labels: Rows
        try:
            labels, cost = intake.label_batch(batch, args.model)
        except (ValueError, subprocess.SubprocessError) as exc:
            failed.append(f"{type(exc).__name__}: {exc}"[:120])
            return []
        costs.append(cost)
        return labels

    each_done([partial(job, batch) for batch in batches], args.workers, args.labels)
    rows = intake.finding_rows(admitted, load_labels(paths))
    outside_repo(args.findings).write_text(render_rows(rows), encoding="utf-8")
    unlabeled = sum(row["merged"] and row["defect_class"] is None for row in rows)
    print(json.dumps({"unlabeled": unlabeled, "cost_usd": round(sum(costs), 2), "failed": failed}))
    return EXIT_NO_RESULT if unlabeled else EXIT_OK


def build(args: argparse.Namespace) -> int:
    out = args.dir / CORPUS
    old = read_rows(out) if out.exists() else []
    known = {r["fix"] for r in old if not (args.retry and r["status"] in RETRY)}
    todo = [c for c in load_candidates(read_rows(args.findings)) if c.fix not in known]
    args.dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="oneshot-", dir=args.scratch) as scratch:
        jobs = [
            lambda c=case: [build_case(REPO_ROOT, args.venv, c, Path(scratch) / c.fix)]
            for case in todo
        ]
        each_done(jobs, args.workers, out)
    latest = {row["fix"]: row for row in read_rows(out)}
    rows = sorted(latest.values(), key=lambda row: (row["pr"], row["fix"]))
    out.write_text(render_rows(rows), encoding="utf-8")
    print(json.dumps({"candidates": len(rows), "ready": sum(r["status"] == READY for r in rows)}))
    return EXIT_OK


def run(args: argparse.Namespace) -> int:
    out = args.dir / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    seen = {row["id"] for row in read_rows(out)} if out.exists() else set()
    ids = args.ids.read_text(encoding="utf-8").split() if args.ids else None
    picked = report.select_cases(read_rows(args.dir / CORPUS), args.split, args.per_pr, ids)
    todo = [row for row in picked if row["id"] not in seen][: args.limit]
    print(json.dumps({"cases": len(todo), "already_run": len(seen), "model": args.model}))
    if args.dry_run or not todo:
        return EXIT_OK
    with tempfile.TemporaryDirectory(prefix="oneshot-", dir=args.scratch) as scratch:
        root = Path(scratch)
        with open_gateway(os.environ, root / "gateway.sock") as gateway:
            solver = Solver(REPO_ROOT, args.venv, gateway, args.model)
            spent: list[float] = []

            def job(row: dict[str, Any]) -> Rows:
                if sum(spent) >= args.max_cost_usd:
                    return []
                rows: Rows = run_case(solver, case_of(row), row, root / row["id"], args.attempts)
                spent.extend(float(r.get("cost_usd") or 0) for r in rows)
                return rows

            made = each_done([partial(job, row) for row in todo], args.workers, out)
    missing = [row["id"] for row in made if row["verdict"] == "no-result"]
    skipped = len(todo) - len({row["id"] for row in made})
    told = {"attempts": len(made), "cost_usd": round(sum(spent), 2)}
    print(json.dumps({**told, "no_result": missing, "over_cost_cap": skipped}))
    return EXIT_NO_RESULT if missing or skipped else EXIT_OK


def reviewer_rates() -> dict[str, dict[str, Any]]:
    """The measured catch rate of the repository's reviewer, per class and overall."""
    aggregate = json.loads(REVIEWER.read_text(encoding="utf-8"))["aggregate"]
    return {**aggregate["by_class"], "all": aggregate["caught_top5"]}


def summarize(args: argparse.Namespace) -> int:
    runs = {path.name: read_rows(path) for path in sorted((args.dir / "runs").glob("*.jsonl"))}
    summary = report.summarize(read_rows(args.dir / CORPUS), runs, reviewer_rates())
    text = json.dumps(summary, indent=1, ensure_ascii=False) + "\n"
    target = args.dir / SUMMARY
    if args.check:
        same = target.exists() and target.read_text(encoding="utf-8") == text
        print(json.dumps({"matches": same}))
        return EXIT_OK if same else EXIT_DRIFT
    target.write_text(text, encoding="utf-8")
    print(report.render_tables(summary))
    return EXIT_OK


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, default=CORPUS_DIR, help="corpus directory")
    commands = parser.add_subparsers(dest="command", required=True)
    live = argparse.ArgumentParser(add_help=False)
    live.add_argument("--venv", type=Path, required=True, help="environment without this project")
    live.add_argument("--scratch", type=Path, help="parent for temporary trees")
    live.add_argument("--workers", type=int, default=8)
    taken = commands.add_parser("admit", help="read findings out of a mined dump")
    taken.add_argument("--dump", type=Path, required=True, help="dump from the review miner")
    taken.add_argument("--out", type=Path, required=True, help="admitted rows, with review text")
    taken.add_argument("--last-pr", type=int, default=sys.maxsize)
    taken.set_defaults(call=admit)
    named = commands.add_parser("label", help="class the findings that have no label")
    for flag in ("--admitted", "--labels", "--findings"):
        named.add_argument(flag, type=Path, required=True)
    named.add_argument("--model", required=True)
    named.add_argument("--workers", type=int, default=8)
    named.set_defaults(call=label)
    made = commands.add_parser("build", parents=[live], help="screen findings into cases")
    made.add_argument("--findings", type=Path, required=True, help="admitted findings, JSONL")
    made.add_argument("--retry", action="store_true", help="rerun rows a busy machine can spoil")
    made.set_defaults(call=build)
    ran = commands.add_parser("run", parents=[live], help="run a model on ready cases")
    ran.add_argument("--model", required=True)
    ran.add_argument("--out", type=Path, required=True, help="run file, relative to --dir")
    ran.add_argument("--split", choices=("derive", "heldout"))
    ran.add_argument("--per-pr", type=int, default=1, help="cases per pull request")
    ran.add_argument("--ids", type=Path, help="run only the ids in this file")
    ran.add_argument("--limit", type=int)
    ran.add_argument("--max-cost-usd", type=float, required=True, help="start no case past this")
    ran.add_argument("--attempts", type=int, default=1)
    ran.add_argument("--dry-run", action="store_true")
    ran.set_defaults(call=run)
    told = commands.add_parser("report", help="score the runs")
    told.add_argument("--check", action="store_true", help="compare, write nothing")
    told.set_defaults(call=summarize)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if getattr(args, "venv", None) is not None:
        args.venv = args.venv.absolute()
    try:
        return int(args.call(args))
    except (OSError, ValueError, KeyError, SandboxError) as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
