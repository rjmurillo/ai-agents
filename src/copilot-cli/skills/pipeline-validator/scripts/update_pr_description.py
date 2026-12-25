"""Record passing pipeline runs in the PR description's Validation section.

Phase 4 of the pipeline-validator driver (ADR-127). It re-reads each named run
and writes nothing unless every one succeeded on ``HEAD`` and is a run of the
named pipeline type. In the ``## Validation`` section it ticks the checklist
line for each pipeline, swaps a ``[link]`` placeholder for the run URL, and
keeps one marked block of run links, replaced on each call. A line that says
more than the result, such as a sign-off, stays as it is. Then it reads the
description back.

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
from typing import TYPE_CHECKING

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pv_ado import (
    COMMON_REASONS,
    RUN_ID,
    Parser,
    StopError,
    Target,
    as_dict,
    az,
    az_dict,
    script_main,
)
from pv_pipelines import classify_pipeline

if TYPE_CHECKING:
    from pv_protocol import Result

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
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
ITEM_RE = re.compile(r"^(\s*[-*+]\s+)\[[ xX]\]")
# The placeholder of the PR template, not the text of a Markdown link.
PLACEHOLDER_RE = re.compile(r"\[link\](?![(\[])", re.IGNORECASE)
# The same placeholder, or a Markdown link whose run link is already cut out.
FILLED_RE = re.compile(r"\[link\](?:\(\))?(?![(\[])", re.IGNORECASE)
# What may stand beside the pipeline names in an item that only states the result.
RESULT_RE = re.compile(
    r"(?:ado|azure|devops|pipelines?|pass(?:es|ed)?|succeed(?:s|ed)?|complete[sd]?"
    r"|successful(?:ly)?|is|are|green|and|[\s!-/:-@\[-`{-~\u2013\u2014\u2705\u2714\ufe0f])*",
    re.IGNORECASE,
)
RUN_URL = r"https://[^\s)\]]+/_build/results\?buildId=\d+(?:&[\w.%=-]+)*"
# A run link, alone or behind a label that only names the old run, such as "[run 12]".
RUN_LINK_RE = re.compile(rf"\[(?:run|build)?\s*#?\d*\]\({RUN_URL}\)|{RUN_URL}", re.IGNORECASE)


def run_arg(value: str) -> tuple[str, int]:
    """Check a ``--run`` value for argparse.

    Returns:
        The pipeline type and the run id.

    Raises:
        argparse.ArgumentTypeError: ``value`` names no known type.
    """
    kind, _, run_id = value.partition("=")
    if kind not in LABELS:
        message = "run must be pr=<id>, buddy-build=<id>, or buddy-release=<id>"
        raise argparse.ArgumentTypeError(message)
    return kind, RUN_ID(run_id)


def build_parser() -> Parser:
    """Declare the arguments.

    Returns:
        The parser.
    """
    parser = Parser(SCRIPT)
    parser.add_argument("--pr-id", type=RUN_ID, required=True)
    parser.add_argument("--run", type=run_arg, action="append", required=True, dest="runs")
    return parser


def split_section(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Cut the description around its Validation section.

    Returns:
        Everything up to and including the heading, the section body, and the rest.
    """
    heads = [
        (i, m.group(1).lower()) for i, line in enumerate(lines) if (m := HEADING_RE.match(line))
    ]
    starts = [i for i, name in heads if name == "validation"]
    if not starts:
        return [*lines, *([""] if lines else []), "## Validation"], [], []
    start = starts[0]
    end = next((i for i, _ in heads if i > start), len(lines))
    return lines[: start + 1], lines[start + 1 : end], lines[end:]


def without_block(body: list[str]) -> list[str]:
    """Drop the earlier marked block. Without both marks in order, drop only the marks.

    Returns:
        The other lines.
    """
    marks = [line.strip() for line in body]
    if MARK_START in marks and MARK_END in marks[marks.index(MARK_START) :]:
        start = marks.index(MARK_START)
        body = body[:start] + body[marks.index(MARK_END, start) + 1 :]
    return [line for line in body if line.strip() not in {MARK_START, MARK_END}]


def tick(line: str, urls: dict[str, str]) -> str:
    """Tick a checklist item that names passing pipelines only, and fill its link.

    An item counts when it holds only pipeline names, result words, and run links or
    their placeholder. Any other text is a claim of its author. A run link from an
    earlier session is replaced. The tick beside such a link goes away when a named
    pipeline did not pass this time, or when the item names two pipelines.

    Returns:
        The changed line.
    """
    named = [kind for kind, pattern in LINE_PATTERNS.items() if pattern.search(line)]
    item = ITEM_RE.match(line)
    if not named or not item:
        return line
    text = line[item.end() :]
    for pattern in (*(LINE_PATTERNS[kind] for kind in named), RUN_LINK_RE, FILLED_RE):
        text = pattern.sub("", text)
    if not RESULT_RE.fullmatch(text):
        return line
    old = RUN_LINK_RE.search(line)
    if not all(kind in urls for kind in named) or (old and len(named) > 1):
        return ITEM_RE.sub(r"\1[ ]", line) if old else line
    if len(named) == 1:
        url = urls[named[0]]
        line = PLACEHOLDER_RE.sub(lambda _: url, RUN_LINK_RE.sub(lambda _: url, line))
    return ITEM_RE.sub(r"\1[x]", line)


def rewrite(description: str, urls: dict[str, str]) -> str:
    """Update the Validation section for ``urls``.

    Returns:
        The new description.
    """
    before, body, after = split_section(description.splitlines())
    kept = "\n".join(tick(line, urls) for line in without_block(body)).rstrip()
    block = [
        MARK_START,
        *(f"- [x] {LABELS[kind]}: {url} (succeeded)" for kind, url in urls.items()),
        MARK_END,
    ]
    middle = [kept] if kept else []
    return "\n".join([*before, *middle, "", *block, *(["", *after] if after else [])])


def run_urls(args: argparse.Namespace, target: Target, result: Result) -> dict[str, str]:
    """Read each named run again.

    Returns:
        The web address of each run, by pipeline type.

    Raises:
        StopError: A type is given twice, a run did not succeed on HEAD, or it is a
            run of another pipeline type.
    """
    named = dict(args.runs)
    if len(named) < len(args.runs):
        detail = "a pipeline type is given twice"
        raise StopError(2, "invalid-args", detail)
    runs = {kind: named[kind] for kind in LABELS if kind in named}
    head = target.head()
    stale = []
    for kind, run_id in runs.items():
        run = az_dict(["pipelines", "runs", "show", f"--id={run_id}", *target.scope])
        state = f"{run.get('status')}/{run.get('result')}"
        result.add("RUN", f"{kind} {run_id} {state}")
        if state != "completed/succeeded" or run.get("sourceVersion") != head:
            stale.append(f"{kind} run {run_id} is {state} on commit {run.get('sourceVersion')}")
            continue
        name = as_dict(run.get("definition")).get("name")
        if classify_pipeline(name, target.repo) != kind.upper().replace("-", "_"):
            stale.append(f"{kind} run {run_id} is a run of {name}")
    if stale:
        raise StopError(1, "run-not-succeeded", "; ".join(stale))
    return {kind: target.run_url(run_id) for kind, run_id in runs.items()}


def read_description(target: Target, pr_scope: list[str], branch: str) -> str:
    """Read the PR description.

    Returns:
        The text with plain line ends.

    Raises:
        StopError: The PR is not the one of ``branch`` in this repository.
    """
    details = az_dict(["repos", "pr", "show", *pr_scope])
    repo = as_dict(details.get("repository")).get("name")
    source = details.get("sourceRefName")
    same = source == f"refs/heads/{branch}" and str(repo).lower() == target.repo.lower()
    if not same or details.get("forkSource"):
        raise StopError(1, "pr-mismatch", f"the PR comes from {source} in {repo}")
    return str(details.get("description") or "").replace("\r\n", "\n")


def check_writable(description: str) -> None:
    """Refuse a description that Azure DevOps or its CLI would not store as it is.

    Raises:
        StopError: The description is too long, or starts with ``@``.
    """
    size = len(description)
    # The Azure CLI reads a value that starts with @ as a file name.
    unsafe = description.startswith("@")
    if unsafe or size > MAX_DESCRIPTION_CHARS:
        reason = "description-unsafe" if unsafe else "description-too-long"
        detail = f"{size} characters, limit {MAX_DESCRIPTION_CHARS}, starts with @: {unsafe}"
        raise StopError(1, reason, detail)


def update(args: argparse.Namespace, target: Target, result: Result) -> Result:
    """Write the run links into the PR, and read them back.

    Returns:
        The ended result.

    Raises:
        StopError: The PR does not hold what was written.
    """
    result.add("PR_ID", args.pr_id)
    branch = target.branch()
    urls = run_urls(args, target, result)
    # `az repos pr show` and `update` are scoped by PR id: they reject --project.
    pr_scope = [f"--id={args.pr_id}", f"--organization={target.org}"]
    before = read_description(target, pr_scope, branch)
    after = rewrite(before, urls)
    if after == before:
        result.add("UPDATED", "no-change")
        return result.next("report")
    check_writable(after)
    az(["repos", "pr", "update", *pr_scope, f"--description={after}"])
    if read_description(target, pr_scope, branch).rstrip() != after.rstrip():
        raise StopError(3, "readback-mismatch", "the PR does not hold the written description")
    result.add("UPDATED", "yes")
    return result.next("report")


if __name__ == "__main__":
    sys.exit(script_main(build_parser(), REASONS, update, sys.argv[1:]))
