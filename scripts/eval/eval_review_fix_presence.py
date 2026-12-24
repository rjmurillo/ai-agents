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
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "evals" / "review-fix-presence" / "corpus.json"
_PLUGIN = "src/claude"
_SCRIPTS = "skills/github/scripts/pr"
_CHECKER = "check_review_thread_resolution_shas"
_SHA = re.compile(r"[0-9a-f]{40}")
_LABELS = ("present", "absent")
_WORKERS = 8
_GIT_TIMEOUT_SECONDS = 120

Case = dict[str, Any]
BuildReport = Callable[..., dict[str, Any]]


class CorpusError(ValueError):
    """The corpus file does not have the expected shape."""


class GitError(RuntimeError):
    """A git command failed, so no score can be given."""


def _git(repo: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"git {args[0]}: {exc}") from exc
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {args[0]} exited {result.returncode}: {message}")
    return result.stdout


def _check_case(case: object) -> Case:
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
            return cast(Case, case)
    raise CorpusError(f"bad case: {json.dumps(case)[:200]}")


def load_corpus(path: Path) -> list[Case]:
    """Read and check the corpus; ids must be unique."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CorpusError(f"cannot read {path}: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        raise CorpusError("corpus needs a cases list")
    cases = [_check_case(case) for case in payload["cases"]]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise CorpusError("corpus is empty or repeats an id")
    return cases


def _has_commit(repo: Path, sha: str) -> bool:
    try:
        _git(repo, "cat-file", "-e", f"{sha}^{{commit}}")
    except GitError:
        return False
    return True


def fetch_missing_heads(repo: Path, cases: list[Case]) -> None:
    """Fetch pull refs whose pinned head or fix commit is not in the clone."""
    missing = {
        case["pr"]
        for case in cases
        if not (_has_commit(repo, case["head"]) and _has_commit(repo, case["sha"]))
    }
    if missing:
        refs = [f"refs/pull/{number}/head" for number in sorted(missing)]
        _git(repo, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "origin", *refs)


@contextlib.contextmanager
def plugin_root(repo: Path, ref: str | None) -> Iterator[Path]:
    """Yield the plugin tree of the working tree, or of ``ref`` in a temporary directory."""
    if ref is None:
        yield repo / _PLUGIN
        return
    archive = _git(repo, "archive", "--format=tar", ref, "--", _PLUGIN)
    with tempfile.TemporaryDirectory(prefix="fix-presence-") as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(directory, filter="data")
        yield Path(directory) / _PLUGIN


def load_build_report(plugin: Path) -> BuildReport:
    """Import ``build_report`` from the checker under ``plugin``.

    The copy stays private: ``sys.modules`` gets its earlier entries back, so a
    caller that already imported the checker keeps its own module.
    """
    scripts = plugin / _SCRIPTS
    names = (_CHECKER, "commit_ancestry")
    earlier = {name: sys.modules.pop(name) for name in names if name in sys.modules}
    sys.path.insert(0, str(scripts))
    try:
        module = importlib.import_module(_CHECKER)
    finally:
        sys.path.remove(str(scripts))
        for name in names:
            sys.modules.pop(name, None)
        sys.modules.update(earlier)
    if Path(str(module.__file__)).resolve().parent != scripts.resolve():
        raise CorpusError(f"loaded {module.__file__}, not the checker under {scripts}")
    build_report: BuildReport = module.build_report
    return build_report


def _thread(case: Case) -> dict[str, Any]:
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


def judge(case: Case, build_report: BuildReport, repo: Path) -> dict[str, Any]:
    """Run one case through the checker and return its status and verdict."""
    report = build_report("o", "r", case["pr"], case["head"], [_thread(case)], True, str(repo))
    references = report["references"]
    if len(references) != 1 or not references[0]["reachable"]:
        raise GitError(f"{case['id']}: the cited commit did not resolve as an ancestor")
    status = references[0]["status"]
    return {
        **{key: case[key] for key in ("id", "pr", "set", "label")},
        "status": status,
        "detail": references[0].get("fix_detail", ""),
        "flagged": status != "reachable",
    }


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return counts, precision, recall, and F1 for the ``absent`` label."""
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


def run(cases: list[Case], repo: Path, ref: str | None) -> dict[str, Any]:
    """Score every case with the checker at ``ref`` or in the working tree."""
    with plugin_root(repo, ref) as plugin:
        build_report = load_build_report(plugin)
        with ThreadPoolExecutor(_WORKERS) as pool:
            rows = list(pool.map(lambda case: judge(case, build_report, repo), cases))
    revision = _git(repo, "rev-parse", ref or "HEAD").decode().strip()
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
        return 2
    try:
        cases = load_corpus(args.corpus)
        if not args.no_fetch:
            fetch_missing_heads(args.repo, cases)
        result = run(cases, args.repo, args.ref)
    except CorpusError as exc:
        print(f"Corpus error: {exc}", file=sys.stderr)
        return 2
    except GitError as exc:
        print(f"Git error: {exc}", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
