#!/usr/bin/env python3
"""Score how well the resolved-thread SHA checker finds fixes that are gone at the head.

Each corpus case is one resolved review thread on a real pull request: the thread
path, the cited fix commit, the pull request head, and a label that says whether
the fix still stands there. The runner feeds each case to ``build_report`` as a
resolved thread and reads the reference status. Any status other than
``reachable`` counts as "flagged". A flagged case labeled ``absent`` is a hit.

``--ref`` scores the checker as it was at another commit, so a before number and
an after number come from the same path. No model and no GitHub API call is used.
Missing heads are fetched from ``refs/pull/<n>/head``.

Exit codes: 0 scored, 2 usage or corpus error, 3 git failure.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import re
import sys
import tarfile
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.validation.portability_git import run_git

if TYPE_CHECKING:
    from collections.abc import Generator

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "evals" / "review-fix-presence" / "corpus.json"
PLUGIN = "src/claude"
CHECKER = "check_review_thread_resolution_shas"
_SCRIPTS = "skills/github/scripts/pr"
_SHA = re.compile(r"[0-9a-f]{40}")
_LABELS = ("present", "absent")
_WORKERS = 8
# Small batches keep each fetch inside the time limit of run_git.
_FETCH_BATCH = 10
EXIT_CORPUS = 2
EXIT_GIT = 3

Case = dict[str, Any]
Row = dict[str, Any]
BuildReport = Callable[..., Row]


class EvalError(Exception):
    """No score can be given; ``exit_code`` says why."""

    def __init__(self, message: str, exit_code: int) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def git_output(repo: Path, *args: str) -> bytes:
    result = run_git(repo, *args)
    if result is None or result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip() if result else "cannot start git"
        message = f"git {args[0]}: {reason}"
        raise EvalError(message, EXIT_GIT)
    return result.stdout


def _check_case(case: Case) -> Case:
    match case:
        case {
            "id": str(),
            "pr": int(number),
            "head": str(head),
            "sha": str(sha),
            "path": str(path),
            "set": str(),
            "label": str(label),
        } if (
            number > 0
            and _SHA.fullmatch(head)
            and _SHA.fullmatch(sha)
            and path
            and label in _LABELS
        ):
            return case
    message = f"bad case: {json.dumps(case)[:200]}"
    raise EvalError(message, EXIT_CORPUS)


# The corpus must hold at least one case, and ids must be unique.
def load_corpus(path: Path) -> list[Case]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        message = f"cannot read {path}: {exc}"
        raise EvalError(message, EXIT_CORPUS) from exc
    match payload:
        case {"cases": [_, *_] as entries}:
            cases = [_check_case(case) for case in entries]
        case _:
            cases = []
    if not cases or len({case["id"] for case in cases}) != len(cases):
        message = f"{path} needs a cases list with unique ids"
        raise EvalError(message, EXIT_CORPUS)
    return cases


def _has_commit(repo: Path, sha: str) -> bool:
    result = run_git(repo, "cat-file", "-e", f"{sha}^{{commit}}")
    return result is not None and result.returncode == 0


def fetch_missing_heads(repo: Path, cases: list[Case]) -> None:
    """Fetch pull refs whose pinned head or fix commit is not in the clone."""
    missing = sorted(
        {
            case["pr"]
            for case in cases
            if not (_has_commit(repo, case["head"]) and _has_commit(repo, case["sha"]))
        }
    )
    for start in range(0, len(missing), _FETCH_BATCH):
        refs = [f"refs/pull/{number}/head" for number in missing[start : start + _FETCH_BATCH]]
        flags = ("--quiet", "--no-tags", "--no-write-fetch-head")
        git_output(repo, "fetch", *flags, "origin", *refs)


@contextlib.contextmanager
def plugin_root(repo: Path, ref: str | None) -> Generator[Path]:
    """Give the plugin tree of the working tree, or of ``ref`` in a temporary directory.

    Yields:
        The plugin root. A temporary one is gone after the ``with`` block.
    """
    if ref is None:
        yield repo / PLUGIN
        return
    archive = git_output(repo, "archive", "--format=tar", ref, "--", PLUGIN)
    with tempfile.TemporaryDirectory(prefix="fix-presence-") as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(directory, filter="data")
        yield Path(directory) / PLUGIN


# The imported copy stays private: ``sys.modules`` gets its earlier entries back,
# so a caller that already imported the checker keeps its own module.
def load_build_report(plugin: Path) -> BuildReport:
    scripts = plugin / _SCRIPTS
    names = (CHECKER, "commit_ancestry", "fix_presence", "git_process")
    earlier = {name: sys.modules.pop(name) for name in names if name in sys.modules}
    sys.path.insert(0, str(scripts))
    try:
        module = importlib.import_module(CHECKER)
    except ImportError as exc:
        message = f"no usable checker under {scripts}: {exc}"
        raise EvalError(message, EXIT_CORPUS) from exc
    finally:
        sys.path.remove(str(scripts))
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(earlier)
    if Path(str(module.__file__)).resolve().parent != scripts.resolve():
        message = f"loaded {module.__file__}, not the checker under {scripts}"
        raise EvalError(message, EXIT_CORPUS)
    return cast("BuildReport", module.build_report)


def _thread(case: Case) -> Case:
    comment = {
        "id": case["id"],
        "databaseId": 1,
        "body": f"Fixed in {case['sha']}.",
        "author": {"login": "eval"},
        "createdAt": "2026-01-01T00:00:00Z",
    }
    return {
        "id": case["id"],
        "isResolved": True,
        "path": case["path"],
        "line": 1,
        "comments": {"totalCount": 1, "nodes": [comment]},
    }


def judge(case: Case, build_report: BuildReport, repo: Path) -> Row:
    report = build_report(
        "o",
        "r",
        case["pr"],
        case["head"],
        [_thread(case)],
        thread_pages_complete=True,
        repo_path=str(repo),
    )
    match report["references"]:
        case [{"reachable": True, "status": str(status)} as reference]:
            return {
                **{key: case[key] for key in ("id", "pr", "set", "label")},
                "status": status,
                "detail": reference.get("fix_detail", ""),
                "flagged": status != "reachable",
            }
    message = f"{case['id']}: the cited commit did not resolve as an ancestor"
    raise EvalError(message, EXIT_GIT)


# Counts, precision, recall, and F1 for the ``absent`` label.
def score(rows: list[Row]) -> Row:
    hits = sum(row["flagged"] and row["label"] == "absent" for row in rows)
    false_alarms = sum(row["flagged"] and row["label"] == "present" for row in rows)
    misses = sum(not row["flagged"] and row["label"] == "absent" for row in rows)
    flagged, absent = hits + false_alarms, hits + misses
    total = 2 * hits + false_alarms + misses
    return {
        "cases": len(rows),
        "absent": absent,
        "hits": hits,
        "false_alarms": false_alarms,
        "misses": misses,
        "precision": round(hits / flagged, 3) if flagged else None,
        "recall": round(hits / absent, 3) if absent else None,
        "f1": round(2 * hits / total, 3) if total else None,
    }


# Score every case with the checker at ``ref``, or in the working tree.
def run(cases: list[Case], repo: Path, ref: str | None) -> Row:
    with plugin_root(repo, ref) as plugin:
        build_report = load_build_report(plugin)
        # The first case runs alone: the checker's shared Markdown parser builds its
        # rules on first use, and that is not safe across threads.
        rows = [judge(cases[0], build_report, repo)]
        with ThreadPoolExecutor(_WORKERS) as pool:
            rows += pool.map(lambda case: judge(case, build_report, repo), cases[1:])
    revision = git_output(repo, "rev-parse", ref or "HEAD").decode().strip()
    sets = sorted({row["set"] for row in rows})
    return {
        "checker": revision if ref else f"working tree on {revision}",
        "all": score(rows),
        "sets": {name: score([row for row in rows if row["set"] == name]) for name in sets},
        "errors": [row for row in rows if row["flagged"] != (row["label"] == "absent")],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--corpus", type=Path, default=CORPUS, help="Corpus JSON file")
    parser.add_argument("--repo", type=Path, default=ROOT, help="Local clone with an origin remote")
    parser.add_argument("--ref", help="Score the checker at this commit, not the working tree")
    parser.add_argument("--no-fetch", action="store_true", help="Do not fetch missing pull refs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.ref is not None and args.ref.startswith("-"):
        print("--ref must be a commit, not an option", file=sys.stderr)
        return EXIT_CORPUS
    try:
        cases = load_corpus(args.corpus)
        if not args.no_fetch:
            fetch_missing_heads(args.repo, cases)
        result = run(cases, args.repo, args.ref)
    except EvalError as exc:
        print(f"No score: {exc}", file=sys.stderr)
        return exc.exit_code
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
