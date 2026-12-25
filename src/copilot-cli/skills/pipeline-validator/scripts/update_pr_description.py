#!/usr/bin/env python3
"""Record passing pipeline runs in the PR description's Validation section.

Phase 4 of the pipeline-validator driver (ADR-127). It re-reads each named run
and writes nothing unless every one succeeded on ``HEAD``. In the
``## Validation`` section it ticks the checklist line for each pipeline, swaps
a ``[link]`` placeholder for the run URL, and keeps one marked block of run
links, replaced on each call. Then it reads the description back.

Exit codes (ADR-035): 0 ``NEXT: report``; 1 a logic STOP (a run did not
succeed on HEAD, the PR is not this branch's, the description cannot be
written); 2 a config STOP; 3 an Azure DevOps error or a readback mismatch;
4 an auth failure.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _pv_ado import COMMON_REASONS, RUN_ID, Parser, StopError, Target, script_main
from _pv_protocol import Result

SCRIPT = "update_pr_description.py"
REASONS = COMMON_REASONS | {
    "run-not-succeeded",
    "pr-mismatch",
    "description-too-long",
    "description-unsafe",
    "readback-mismatch",
}
MAX_DESCRIPTION_CHARS = 4000  # Azure DevOps PR description limit
MARK_START = "<!-- pipeline-validator:runs -->"
MARK_END = "<!-- /pipeline-validator:runs -->"
LABELS = {"pr": "PR build", "buddy-build": "Buddy build", "buddy-release": "Buddy release"}
LINE_PATTERNS = {
    "pr": re.compile(r"\b(pr|pull ?request)\s+(build|pipeline)\b", re.IGNORECASE),
    "buddy-build": re.compile(r"\bbuddy\s+build\b", re.IGNORECASE),
    "buddy-release": re.compile(r"\bbuddy\s+release\b", re.IGNORECASE),
}
_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
_UNCHECKED_RE = re.compile(r"^(\s*[-*+]\s+)\[ \]")
_CHECKED_RE = re.compile(r"^(\s*[-*+]\s+)\[[xX]\]")
_RUN_URL_RE = re.compile(r"https://[^\s)\]]+/_build/results\?buildId=\d+")


def run_arg(value: str) -> tuple[str, int]:
    kind, _, run_id = value.partition("=")
    if kind not in LABELS:
        raise argparse.ArgumentTypeError(
            "run must be pr=<id>, buddy-build=<id>, or buddy-release=<id>"
        )
    return kind, RUN_ID(run_id)


def build_parser() -> Parser:
    parser = Parser(SCRIPT)
    parser.add_argument("--pr-id", type=RUN_ID, required=True)
    parser.add_argument("--run", type=run_arg, action="append", required=True, dest="runs")
    return parser


def _split_section(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Return (up to and including the Validation heading, its body, the rest)."""
    heads = [
        (i, m.group(1).lower()) for i, line in enumerate(lines) if (m := _HEADING_RE.match(line))
    ]
    start = next((i for i, name in heads if name == "validation"), None)
    if start is None:
        return [*lines, *([""] if lines else []), "## Validation"], [], []
    end = next((i for i, _ in heads if i > start), len(lines))
    return lines[: start + 1], lines[start + 1 : end], lines[end:]


def _without_block(body: list[str]) -> list[str]:
    """Drop the earlier marked block. Without both marks in order, drop only the marks."""
    marks = [line.strip() for line in body]
    if MARK_START in marks and MARK_END in marks[marks.index(MARK_START) :]:
        start = marks.index(MARK_START)
        body = body[:start] + body[marks.index(MARK_END, start) + 1 :]
    return [line for line in body if line.strip() not in {MARK_START, MARK_END}]


def _tick(line: str, urls: dict[str, str]) -> str:
    """Tick a checklist line that names passing pipelines only, and fill its link.

    A run link from an earlier session is replaced. When a named pipeline did not
    pass this time, the tick beside such a link goes away.
    """
    named = [kind for kind, pattern in LINE_PATTERNS.items() if pattern.search(line)]
    if not named or not all(kind in urls for kind in named):
        stale = named and _RUN_URL_RE.search(line)
        return _CHECKED_RE.sub(r"\1[ ]", line) if stale else line
    if len(named) == 1:
        line = _RUN_URL_RE.sub(lambda _: urls[named[0]], line)
    return _UNCHECKED_RE.sub(r"\1[x]", line).replace("[link]", urls[named[0]])


def rewrite(description: str, urls: dict[str, str]) -> str:
    """Return ``description`` with the Validation section updated for ``urls``."""
    before, body, after = _split_section(description.splitlines())
    kept = "\n".join(_tick(line, urls) for line in _without_block(body)).rstrip()
    block = [
        MARK_START,
        *(f"- [x] {LABELS[kind]}: {url} (succeeded)" for kind, url in urls.items()),
        MARK_END,
    ]
    middle = [kept] if kept else []
    return "\n".join([*before, *middle, "", *block, *(["", *after] if after else [])])


def _run_urls(args: argparse.Namespace, target: Target, result: Result) -> dict[str, str]:
    """Re-read each named run. Raise StopError unless every one succeeded on HEAD."""
    runs = dict(args.runs)
    if len(runs) != len(args.runs):
        raise StopError("invalid-args", 2, "a pipeline type is given twice")
    head = target.head()
    urls: dict[str, str] = {}
    stale: list[str] = []
    for kind in (name for name in LABELS if name in runs):
        run_id = runs[kind]
        run = target.az_dict(["pipelines", "runs", "show", f"--id={run_id}", *target.scope])
        state = f"{run.get('status')}/{run.get('result')}"
        result.add("RUN", f"{kind} {run_id} {state}")
        if state != "completed/succeeded" or run.get("sourceVersion") != head:
            stale.append(f"{kind} run {run_id} is {state} on commit {run.get('sourceVersion')}")
        urls[kind] = target.run_url(run_id)
    if stale:
        raise StopError("run-not-succeeded", 1, "; ".join(stale))
    return urls


def _read_description(target: Target, pr_scope: list[str], branch: str) -> str:
    details = target.az_dict(["repos", "pr", "show", *pr_scope])
    repository = details.get("repository")
    repo = repository.get("name") if isinstance(repository, dict) else None
    source = details.get("sourceRefName")
    same = source == f"refs/heads/{branch}" and str(repo).lower() == target.repo.lower()
    if not same or details.get("forkSource"):
        raise StopError("pr-mismatch", 1, f"the PR comes from {source} in {repo}")
    return str(details.get("description") or "").replace("\r\n", "\n")


def update(args: argparse.Namespace, target: Target, result: Result) -> Result:
    result.add("PR_ID", args.pr_id)
    branch = target.branch()
    urls = _run_urls(args, target, result)
    # `az repos pr show` and `update` are scoped by PR id: they reject --project.
    pr_scope = [f"--id={args.pr_id}", f"--organization={target.org}"]
    before = _read_description(target, pr_scope, branch)
    after = rewrite(before, urls)
    if after == before:
        result.add("UPDATED", "no-change")
        return result.next("report")
    if len(after) > MAX_DESCRIPTION_CHARS:
        raise StopError(
            "description-too-long", 1, f"{len(after)} characters, limit {MAX_DESCRIPTION_CHARS}"
        )
    if after.startswith("@"):
        # The Azure CLI reads a value that starts with @ as a file name.
        raise StopError("description-unsafe", 1, "the description starts with @")
    target.az(["repos", "pr", "update", *pr_scope, f"--description={after}"])
    if _read_description(target, pr_scope, branch).rstrip() != after.rstrip():
        raise StopError("readback-mismatch", 3, "the PR does not hold the written description")
    result.add("UPDATED", "yes")
    return result.next("report")


def main(argv: list[str] | None = None) -> int:
    return script_main(sys.argv[1:] if argv is None else argv, build_parser(), REASONS, update)


if __name__ == "__main__":
    sys.exit(main())
