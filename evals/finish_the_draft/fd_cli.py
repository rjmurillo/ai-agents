"""Finish the draft: does the toolkit help an agent get a real pull request ready to merge?

Usage, from the repository root:
    uv run --frozen python -m evals.finish_the_draft.fd_cli fetch
    uv run --frozen python -m evals.finish_the_draft.fd_cli validate
    uv run --frozen python -m evals.finish_the_draft.fd_cli plan
    uv run --frozen python -m evals.finish_the_draft.fd_cli run --out DIR --ceiling-usd N
    uv run --frozen python -m evals.finish_the_draft.fd_cli score --out DIR

Only `run` calls a model. The other commands cost nothing.

Exit codes:
    0 ok
    1 logic (a case is not sound, the ceiling or a streak of void runs stopped the run)
    2 config (bad case file, missing commit, no validation stamp, a changed plan, a held lock)
    3 external (git, uv, bubblewrap, or the Claude CLI failed or is missing)
    4 auth (no provider endpoint or key)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

from ..workflow_value import wv_arms
from ..workflow_value.forge import proc
from ..workflow_value.wv_types import Doc, HarnessError
from . import fd_assets, fd_cases, fd_corpus, fd_grade, fd_run, fd_score

if TYPE_CHECKING:
    from collections.abc import Callable

EXIT_OK, EXIT_LOGIC, EXIT_CONFIG, EXIT_EXTERNAL, EXIT_AUTH = range(5)
REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.json")
CACHE = Path.home() / ".cache" / "finish-the-draft"
STAMP = "validated.json"
PLAN = "plan.json"
VERSION_LIMIT = 60


class ConfigError(RuntimeError):
    """The inputs of a command are wrong or do not match an earlier run."""


def _load(args: argparse.Namespace) -> tuple[fd_cases.Corpus, list[fd_cases.Case]]:
    """Read the corpus and pick the cases that the options name.

    Returns:
        The corpus and the cases of this command.

    Raises:
        ConfigError: When the file is bad, a case is unknown, or a commit is missing.
    """
    try:
        corpus = fd_cases.load(args.cases)
    except HarnessError as exc:
        raise ConfigError(exc.message) from exc
    known = {case.id: case for case in corpus.cases}
    if unknown := sorted(set(args.case or ()) - set(known)):
        msg = f"unknown case: {', '.join(unknown)}"
        raise ConfigError(msg)
    if gone := fd_cases.missing(REPO, [*fd_cases.commits(corpus), corpus.env_commit]):
        msg = f"{len(gone)} commit(s) are not in this clone; run the fetch command first"
        raise ConfigError(msg)
    cases = [known[name] for name in args.case] if args.case else corpus.cases
    if getattr(args, "toolkit_ref", ""):
        cases = [case for case in cases if not case.ships]
    return corpus, cases


def _need_hidden(paths: list[Path]) -> None:
    """Refuse a folder that a jailed agent could read. The clone holds every fix.

    Raises:
        ConfigError: When a folder is not under the home folder, which is what the jail hides.
    """
    try:
        wv_arms.check_hidden(paths)
    except HarnessError as exc:
        raise ConfigError(exc.message) from exc


def cmd_fetch(args: argparse.Namespace) -> int:
    """Get the pull request commits. They live on `refs/pull/N/head`, not on a branch.

    Returns:
        The exit code.
    """
    corpus = fd_cases.load(args.cases)
    gone = fd_cases.missing(REPO, fd_cases.commits(corpus))
    if gone:
        numbers = sorted(
            {case.pr for case in corpus.cases if {case.base, case.draft, case.fix} & set(gone)}
        )
        refs = [f"refs/pull/{number}/head" for number in numbers]
        run_here(["git", "fetch", "-q", "--no-tags", "origin", *refs])
    left = fd_cases.missing(REPO, fd_cases.commits(corpus))
    print(f"fetched {len(gone) - len(left)} commit(s), {len(left)} still missing")
    return EXIT_EXTERNAL if left else EXIT_OK


def run_here(argv: list[str]) -> str:
    """Run a command with the caller's environment, which holds its git login.

    Returns:
        The standard output.

    Raises:
        HarnessError: When the command fails.
    """
    done = proc.run(argv, REPO, dict(os.environ), limit=fd_cases.GIT_LIMIT)
    if done.returncode != 0:
        msg = f"{' '.join(argv[:3])}: exit {done.returncode}: {done.stderr.strip()[-300:]}"
        raise HarnessError(msg)
    out: str = done.stdout.strip()
    return out


def _check(
    corpus: fd_cases.Corpus, cases: list[fd_cases.Case], cache: Path, workers: int
) -> list[str]:
    seconds = corpus.settings["grade_seconds"]
    assets = {
        base: fd_assets.build(REPO, base, corpus.env_commit, cache)
        for base in sorted({case.base for case in cases})
    }

    def one(case: fd_cases.Case) -> list[str]:
        found = fd_corpus.problems(
            case, *fd_corpus.both(REPO, case, assets[case.base], cache, seconds)
        )
        print(f"{case.id}: {'; '.join(found) or 'ok'}", flush=True)
        return found

    with ThreadPoolExecutor(workers) as pool:
        return [line for lines in pool.map(one, cases) for line in lines]


def cmd_validate(args: argparse.Namespace) -> int:
    """Prove each case with no model, and stamp the cache when the whole corpus is sound.

    Returns:
        The exit code.
    """
    corpus, cases = _load(args)
    _need_hidden([args.cache, REPO])
    found = _check(corpus, cases, args.cache, args.workers)
    print(f"{len(cases)} case(s) checked, {len(found)} problem(s)")
    if found:
        return EXIT_LOGIC
    if len(cases) == len(corpus.cases):
        fd_run.write_json(args.cache / STAMP, {"cases_sha256": corpus.sha256})
    return EXIT_OK


def cmd_plan(args: argparse.Namespace) -> int:
    """Print the size and the highest possible cost of a run.

    Returns:
        The exit code.
    """
    corpus, cases = _load(args)
    count = len(fd_run.cells(cases, args.reps or corpus.settings["reps"]))
    cap = corpus.settings["max_run_usd"]
    print(
        f"{len(cases)} cases, {count} runs, at most ${cap:.2f} a run and ${count * cap:.2f} in all"
    )
    return EXIT_OK


def _freeze_plan(out: Path, plan: Doc) -> None:
    """Write the plan of a new run folder, or refuse a folder made with another plan.

    Raises:
        ConfigError: When the folder holds runs of another plan.
    """
    path = out / PLAN
    if not path.is_file():
        out.mkdir(parents=True, exist_ok=True)
        fd_run.write_json(path, plan)
        return
    old = json.loads(path.read_text(encoding="utf-8"))
    if changed := sorted(key for key in old.keys() | plan.keys() if old.get(key) != plan.get(key)):
        msg = f"{out} was started with another {', '.join(changed)}; use a new folder"
        raise ConfigError(msg)


def cmd_run(args: argparse.Namespace) -> int:
    """Run every pending cell. This is the one command that spends money.

    Returns:
        The exit code.

    Raises:
        ConfigError: When the corpus is not validated or the folder holds another plan.
    """
    corpus, cases = _load(args)
    stamp = args.cache / STAMP
    if (
        not stamp.is_file()
        or json.loads(stamp.read_text(encoding="utf-8"))["cases_sha256"] != corpus.sha256
    ):
        msg = "this case file is not validated on this machine; run the validate command first"
        raise ConfigError(msg)
    for tool in ("claude", "bwrap"):
        if shutil.which(tool) is None:
            msg = f"`{tool}` is not on PATH"
            raise HarnessError(msg)
    _need_hidden([args.cache, args.out, REPO])
    ref = (
        fd_cases.git(REPO, "rev-parse", f"{args.toolkit_ref}^{{commit}}").strip()
        if args.toolkit_ref
        else ""
    )
    reps = args.reps or corpus.settings["reps"]
    plan = {
        "cases_sha256": corpus.sha256,
        "cases": [case.id for case in cases],
        "reps": reps,
        "model": args.model or corpus.settings["model"],
        "effort": corpus.settings["effort"],
        "toolkit_ref": ref,
        "cli_version": run_here(["timeout", str(VERSION_LIMIT), "claude", "--version"]),
    }
    setup = fd_run.Setup(
        REPO, args.out, args.cache, corpus, plan["model"], plan["effort"], ref, args.ceiling_usd
    )
    with fd_run.lock(args.out):
        _freeze_plan(args.out, plan)
        todo = fd_run.pending(setup, fd_run.cells(cases, reps))
        print(f"{len(todo)} run(s) to make", flush=True)
        reason = fd_run.drive(setup, todo, args.workers)
    print(f"spent ${fd_run.spent(args.out, corpus.settings['max_run_usd']):.2f}")
    if reason:
        print(f"stopped: {reason}", file=sys.stderr)
        return EXIT_LOGIC
    return EXIT_OK


def cmd_score(args: argparse.Namespace) -> int:
    """Grade each finished run, then write `report.json` and `REPORT.md`.

    Returns:
        The exit code.

    Raises:
        ConfigError: When the folder holds no plan or was made with another case file.
    """
    corpus = fd_cases.load(args.cases)
    path = args.out / PLAN
    if not path.is_file():
        msg = f"{args.out} holds no {PLAN}"
        raise ConfigError(msg)
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan["cases_sha256"] != corpus.sha256:
        msg = f"{args.out} was run with another case file"
        raise ConfigError(msg)
    _need_hidden([args.cache, args.out, REPO])
    known = {case.id: case for case in corpus.cases}
    cases = [known[name] for name in plan["cases"]]

    def one(record: Doc) -> Doc:
        case = known[record["case"]]
        cell = fd_run.Cell(case, record["arm"], record["rep"]).folder(args.out)
        done = cell / "grade.json"
        if not done.is_file():
            assets = fd_assets.build(REPO, case.base, corpus.env_commit, args.cache)
            scratch = args.out / "grading" / f"{case.id}-{record['arm']}-{record['rep']}"
            seconds = corpus.settings["grade_seconds"]
            patch = cell / fd_run.PATCH
            fd_run.write_json(done, fd_grade.grade(REPO, case, patch, assets, scratch, seconds))
        return record | {"grade": json.loads(done.read_text(encoding="utf-8"))}

    with fd_run.lock(args.out), ThreadPoolExecutor(args.workers) as pool:
        records = list(pool.map(one, fd_run.read_records(args.out)))
    report = fd_score.summarize(corpus, cases, records, plan["reps"])
    fd_run.write_json(args.out / "report.json", report)
    text = fd_score.markdown(report, plan)
    (args.out / "REPORT.md").write_text(text, encoding="utf-8")
    print(text)
    return EXIT_OK


COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "fetch": cmd_fetch,
    "validate": cmd_validate,
    "plan": cmd_plan,
    "run": cmd_run,
    "score": cmd_score,
}


def parser() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser.
    """
    top = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subs = top.add_subparsers(dest="command", required=True)
    for name, handler in COMMANDS.items():
        sub = subs.add_parser(name, help=(handler.__doc__ or "").splitlines()[0])
        sub.add_argument("--cases", type=Path, default=CASES, help="the case file")
        sub.add_argument(
            "--cache", type=Path, default=CACHE, help="test environment and plugin trees"
        )
        if name in {"validate", "run", "score"}:
            sub.add_argument("--workers", type=int, default=4, help="parallel jobs (default 4)")
        if name in {"validate", "plan", "run"}:
            sub.add_argument("--case", action="append", help="one case id; repeat for more")
        if name in {"plan", "run"}:
            sub.add_argument("--reps", type=int, default=0, help="runs per arm and case")
            sub.add_argument("--toolkit-ref", default="", help="one toolkit commit for every case")
        if name in {"run", "score"}:
            sub.add_argument("--out", type=Path, required=True, help="the run folder")
        if name == "run":
            sub.add_argument("--model", default="", help="replace the model of the case file")
            sub.add_argument(
                "--ceiling-usd", type=float, required=True, help="spend no more than this"
            )
    return top


def main(argv: list[str] | None = None) -> int:
    """Run one command.

    Returns:
        The exit code.
    """
    args = parser().parse_args(argv)
    try:
        if args.command == "run":
            try:
                wv_arms.provider()
            except HarnessError as exc:
                print(f"error: {exc.message}", file=sys.stderr)
                return EXIT_AUTH
        return COMMANDS[args.command](args)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except (HarnessError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
