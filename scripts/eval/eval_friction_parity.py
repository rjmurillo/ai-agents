#!/usr/bin/env python3
"""Compare how the friction filing gate and the factory loop read the same issue body.

The runner imports the gate and the queue from the checkout it lives in, so the same
file and the same cases measure an old commit and a new one. A case is a mismatch when:

- body: the gate and the factory disagree. The factory reads a body when its status is
  not ``needs_format`` and it holds the counts and the cost the body states.
- label_failure: one label fails while the gate files the body, the issue is in the
  factory queue, and ``read_state`` and the queue disagree on ``unmeasured``.
- published_text: the text the gate checked is not the text ``new_issue.py`` publishes.

``known_open`` cases run and are reported apart. They never count as mismatches.

Exit codes:
    0 - every case agrees
    1 - at least one mismatch
    2 - the cases file is unreadable
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import runpy
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast
from unittest import mock

if TYPE_CHECKING:
    from collections.abc import Sequence
    from types import ModuleType

    from scripts.factory.loop_core import Issue, JsonObject

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = ROOT / "evals" / "friction-parity" / "cases.json"
SKILL = "src.claude.skills.friction.scripts"
NEW_ISSUE = ROOT / "src/claude/skills/github/scripts/issue/new_issue.py"
FRICTION = "friction"
UNMEASURED = "unmeasured"
CREATED = 42
EXIT_OK = 0
EXIT_MISMATCH = 1
EXIT_CONFIG = 2


class Verdict(NamedTuple):
    case: str
    group: str
    agree: bool
    detail: str


def _module(name: str) -> ModuleType:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    return importlib.import_module(name)


def _queue_row(body: str, labels: Sequence[str]) -> tuple[str, JsonObject]:
    """Read one issue through ``build_queue``.

    Returns:
        The status and the queue item.
    """
    queue_module = _module("scripts.factory.loop_queue")
    core = _module("scripts.factory.loop_core")
    config = _module("scripts.factory.loop_config").load_blueprint(core.DEFAULT_BLUEPRINT)["config"]
    issue = {
        "number": CREATED,
        "body": body,
        "author_association": "OWNER",
        "created_at": "2026-12-24T00:00:00Z",
        "labels": [{"name": name} for name in labels],
    }
    queue = queue_module.build_queue([cast("Issue", issue)], config)
    return next((s, queue[s][0]) for s in queue_module.STATUSES if queue[s])


def _body_case(case: JsonObject) -> Verdict:
    body = cast("str", case["body"])
    intended = cast("JsonObject", case["intended"])
    gate = _module("scripts.friction_judge.filing_gate").check_body(body)
    status, item = _queue_row(body, [FRICTION])
    if intended.get(UNMEASURED):
        reads = status == UNMEASURED
    else:
        reads = status not in {"needs_format", UNMEASURED} and all(
            item[key] == intended[key] for key in ("failed_runs", "total_runs", "cost")
        )
    detail = f"gate={'pass' if gate.valid else 'refuse'} factory={status} reads={reads}"
    return Verdict(cast("str", case["id"]), cast("str", case["group"]), gate.valid == reads, detail)


class _Filing(NamedTuple):
    labels: list[str]
    checked: list[str]
    published: list[str]


def _published(args: Sequence[str]) -> str:
    """Build the text ``new_issue.py`` publishes, with its own argument checks.

    Returns:
        The issue text.
    """
    namespace = runpy.run_path(str(NEW_ISSUE))
    request = namespace["_validate_request"](namespace["build_parser"]().parse_args(args), "json")
    return cast("str", request[0])


def _file(body: str, source: str, failing: str = "") -> _Filing:
    """File ``body`` through ``file_issue.main`` against a fake GitHub.

    Args:
        body: The issue body.
        source: ``agent`` or ``human``.
        failing: A label that GitHub refuses. The label script goes on with the others.

    Returns:
        The labels that landed, the texts the gate checked, and the texts published.
    """
    file_issue = _module(f"{SKILL}.file_issue")
    seen = _Filing([], [], [])

    def runner(script: str, args: Sequence[str]) -> tuple[int, str, str]:
        code = 0
        if script == "new_issue.py":
            seen.published.append(_published(args))
        if script == "set_issue_labels.py":
            wanted = args[list(args).index("--labels") + 1].split(",")
            seen.labels.extend(name for name in wanted if name != failing)
            code = 3 if failing in wanted else 0
        reply = {"Success": code == 0, "Data": {"number": CREATED}, "Error": None}
        result = file_issue.call_json.__globals__["RunResult"](code, json.dumps(reply), "")
        return cast("tuple[int, str, str]", result)

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "body.md"
        path.write_text(body, encoding="utf-8")
        argv = ["--title", "T", "--body-file", str(path), "--milestone", "M", "--source", source]
        quiet = contextlib.redirect_stdout(io.StringIO())
        gate = mock.patch.object(file_issue, "validate", wraps=file_issue.validate)
        with gate as validate, quiet:
            file_issue.main(argv, runner=runner)
        seen.checked.extend(call.args[0] for call in validate.call_args_list)
    return seen


def _label_failure(case: JsonObject) -> Verdict:
    body = cast("str", case["body"])
    read_state = _module(f"{SKILL}.read_state")
    split = []
    for failing in (FRICTION, f"{FRICTION}:{UNMEASURED}"):
        filing = _file(body, "agent", failing)
        if not filing.published:
            split.append(f"{failing} fails: no issue was filed")
        labels = filing.labels
        state = read_state.issue_state(labels, []).state
        status = _queue_row(body, labels)[0]
        if FRICTION in labels and (state == UNMEASURED) != (status == UNMEASURED):
            split.append(f"{failing} fails: read_state={state} queue={status}")
    detail = "; ".join(split) or "readers agree"
    return Verdict(cast("str", case["id"]), cast("str", case["group"]), not split, detail)


def _published_text(case: JsonObject) -> Verdict:
    filing = _file(cast("str", case["body"]), cast("str", case["source"]))
    agree = bool(filing.published) and filing.checked == filing.published
    detail = "checked text is the published text" if agree else "published text was not checked"
    return Verdict(cast("str", case["id"]), cast("str", case["group"]), agree, detail)


FLOWS = {"label_failure": _label_failure, "published_text": _published_text}


def run(cases: JsonObject) -> tuple[list[Verdict], list[Verdict]]:
    """Judge every case.

    Returns:
        The scored verdicts and the known-open verdicts.
    """
    bodies = [_body_case(case) for case in cast("list[JsonObject]", cases["bodies"])]
    flows = [
        FLOWS[cast("str", case["flow"])](case) for case in cast("list[JsonObject]", cases["flows"])
    ]
    known = [_body_case(case) for case in cast("list[JsonObject]", cases["known_open"])]
    return [*bodies, *flows], known


def render(scored: Sequence[Verdict], known: Sequence[Verdict]) -> str:
    """Format the verdicts as text.

    Returns:
        One line per case, then the mismatch count.
    """
    rows = [(row, "ok" if row.agree else "MISMATCH") for row in scored]
    rows += [(row, "known-open" if not row.agree else "closed") for row in known]
    lines = [f"{mark:10} {row.case}: {row.detail}" for row, mark in rows]
    bad = sum(not row.agree for row in scored)
    return "\n".join([*lines, f"mismatches: {bad} of {len(scored)}"])


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval.

    Returns:
        0 when every scored case agrees, 1 on a mismatch, 2 when the cases are unreadable.
    """
    parser = argparse.ArgumentParser(description="Compare the friction gate with the factory loop.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES, help="Path to the cases JSON.")
    args = parser.parse_args(argv)
    try:
        cases = cast("JsonObject", json.loads(args.cases.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        print(f"error: cannot read the cases: {error}", file=sys.stderr)
        return EXIT_CONFIG
    scored, known = run(cases)
    print(render(scored, known))
    return EXIT_OK if all(row.agree for row in scored) else EXIT_MISMATCH


if __name__ == "__main__":
    sys.exit(main())
