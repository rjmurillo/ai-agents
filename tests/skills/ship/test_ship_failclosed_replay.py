# taste-lint: ignore file-size -- one suite owns the shared replay fixtures and the failure matrix.
"""Fail-closed replays through the ship driver (v0.7.0 gap closure, workstream W7).

Each test injects one failure and runs ``ship_preflight.py`` or ``ship_pr.py``
to its terminal line. The review-marker validator is the real script. It runs
as a child process against a real marker commit in a ``tmp_path`` git repo.
``gh`` and the checks helper stay the fakes from ``conftest.py``, so no test
reaches a host. The CodeQL replay builds its rollup with the real
``build_output`` of ``get_pr_checks.py``.

``REPLAYS`` holds the result a user reads for each failure. Each replay test
compares its observed result with its row, and
``test_every_replay_result_is_distinct`` checks that no two rows read the same.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.claude_skills_import import import_skill_script
from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import TITLE, invoke, values

GITHUB = "https://github.com/rjmurillo/ai-agents.git"
REVIEW = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "review"
PASSING = {"spec-compliance": "PASS", "analyst": "PASS", "correctness": "PASS"}
PREFLIGHT = ("--check", "tree", "--check", "reviewed", "--check", "pipeline")


class Replay(NamedTuple):
    """What a user reads: the exit code, the terminal line, and the detail that names the cause."""

    code: int
    terminal: str
    detail: str


REPLAYS = {
    "success": Replay(0, "NEXT: publish-then-discharge", "reviewed=PASS axes="),
    "missing-review-report": Replay(
        1, "STOP: check-failed reviewed", "needs exactly one '--- review report ---'"
    ),
    "killed-child": Replay(3, "STOP: validator-config", "killed by signal 9 (SIGKILL)"),
    "unknown-verdict": Replay(
        1, "STOP: check-failed reviewed", "report has a non-passing verdict for: qa"
    ),
    "unknown-coverage": Replay(2, "STOP: validator-config", "named no reviewed axes"),
    "skipped-required-step": Replay(
        1, "STOP: check-failed reviewed", "required axis not declared by the marker"
    ),
    "code-after-review": Replay(
        1, "STOP: check-failed reviewed", "a review marker must be an empty commit"
    ),
    "skipped-review": Replay(1, "STOP: head-not-reviewed", "changes files"),
    "unavailable-codeql": Replay(1, "STOP: check-failed pipeline", "missing=CodeQL"),
}


@pytest.fixture
def real_validator(fakes) -> Path:
    """Put the real marker validator, and the axis names it reads, in the fake skill tree.

    Returns:
        The path of the validator copy that the ship driver starts.
    """
    target = fakes.skills / "review"
    validator = target / "scripts" / "validate_review_marker.py"
    shutil.copyfile(REVIEW / "scripts" / "validate_review_marker.py", validator)
    shutil.copytree(REVIEW / "references", target / "references")
    return validator


@pytest.fixture
def repo(make_repo, fakes) -> Path:
    """A GitHub owner checkout with one low-risk docs commit and no open PR.

    Returns:
        The root of the checkout.
    """
    root = make_repo(GITHUB)
    fakes.no_pr_github()
    (root / "notes.md").write_text("A low-risk docs change.\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "docs: add notes")
    return root


def write_marker(root: Path, rows: dict[str, str] = PASSING, *, report: bool = True) -> None:
    """Write the marker commit as the review skill's marker-and-no-task.md write steps say."""
    marker = import_skill_script(
        "src/claude/skills/review/scripts/validate_review_marker.py", "w7_replay_marker"
    )
    tip = git(root, "rev-parse", "HEAD")
    block = [
        "--- review report ---",
        f"Reviewed-SHA: {tip}",
        *(f"{axis}: {verdict}" for axis, verdict in rows.items()),
        "--- end review report ---",
    ]
    lines, _failure = marker.extract_report("\n".join(block) + "\n")
    message = ["review: /review PASS marker", ""]
    if report:
        message += [*block, ""]
    message.append(f"Reviewed-By: /review@{','.join(rows)} on {tip}")
    if report:
        message.append(f"Review-Artifact: sha256:{marker.report_digest(lines)}")
    scratch = root.parent / "marker"
    scratch.mkdir(exist_ok=True)
    message_file = scratch / "marker-message.txt"
    message_file.write_text("\n".join(message) + "\n", encoding="utf-8")
    git(root, "commit", "-q", "--allow-empty", "-F", str(message_file))


def seen(code: int, lines: list[str], replay: Replay) -> Replay:
    """Give the run as a ``Replay``.

    Returns:
        A row equal to ``replay`` only when the exit code, the terminal line, and the detail match.
    """
    terminal = lines[-1][: len(replay.terminal)]
    detail = replay.detail if any(replay.detail in line for line in lines) else ""
    return Replay(code, terminal, detail)


@pytest.mark.usefixtures("real_validator")
def test_valid_low_risk_change_completes(repo, scripts, capsys):
    """The control: a reviewed docs change clears preflight, so good work is not blocked."""
    write_marker(repo)
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    verify_equal(seen(code, lines, REPLAYS["success"]), REPLAYS["success"])
    verify_equal(
        values(lines, "CHECK"),
        [
            "tree=clean",
            "reviewed=PASS axes=spec-compliance,analyst,correctness",
            "pipeline=DEFERRED no open PR yet",
        ],
    )


@pytest.mark.usefixtures("real_validator")
def test_missing_review_report_is_blocked(repo, scripts, capsys):
    """A bare Reviewed-By trailer with no report block never reads as reviewed."""
    write_marker(repo, report=False)
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    row = REPLAYS["missing-review-report"]
    verify_equal(seen(code, lines, row), row)
    verify(values(lines, "CHECK")[1].startswith("reviewed=FAIL "), str(lines))


@pytest.mark.skipif(os.name == "nt", reason="SIGKILL is POSIX only")
def test_killed_validator_child_is_blocked_and_named(repo, real_validator, scripts, capsys):
    """A validator the kernel kills returns no verdict, and the STOP line says it was killed."""
    write_marker(repo)
    real_validator.write_text(
        "import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n", encoding="utf-8"
    )
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    verify_equal(seen(code, lines, REPLAYS["killed-child"]), REPLAYS["killed-child"])
    verify_equal([line for line in lines if line.startswith("CHECK: reviewed=")], [])


@pytest.mark.usefixtures("repo")
@pytest.mark.parametrize(("rc", "name"), [(-9, "SIGKILL"), (-15, "SIGTERM"), (-250, "unknown")])
def test_validator_killed_by_a_signal_stops_exit_3(scripts, monkeypatch, rc, name):
    """A killed validator returns no verdict: an external STOP that names the signal.

    The detail is the signal alone. A line the child left on stderr is not part of it.
    """
    preflight = scripts[2]
    ctx = preflight.detect_mod.detect(base=None)
    done = scripts[0].Completed(rc, "", "partial output before the kill\n")
    monkeypatch.setattr(preflight.common, "run", lambda *_args, **_kwargs: done)
    outcome = preflight.check_reviewed(ctx, draft=False, require_axes=[])
    verify_equal(type(outcome), preflight.Halt)
    verify_equal((outcome.reason, outcome.code), ("validator-config", 3))
    verify_equal(outcome.detail, f"validator killed by signal {-rc} ({name}); no review verdict")


@pytest.mark.usefixtures("repo")
@pytest.mark.parametrize(
    "case",
    [
        (124, "python: timed out after 120s", 3, "; no review verdict"),
        (126, "python: cannot run: denied", 3, "; no review verdict"),
        (127, "python: not found", 3, "; no review verdict"),
        (2, "error: bad arguments", 2, ""),
    ],
    ids=["timeout", "cannot-run", "not-found", "usage-error"],
)
def test_validator_that_gave_no_result_stops_exit_3(scripts, monkeypatch, case):
    """A validator that timed out or could not start gave no verdict; a usage error stays exit 2."""
    rc, stderr, code, tail = case
    preflight = scripts[2]
    ctx = preflight.detect_mod.detect(base=None)
    done = scripts[0].Completed(rc, "", stderr + "\n")
    monkeypatch.setattr(preflight.common, "run", lambda *_args, **_kwargs: done)
    outcome = preflight.check_reviewed(ctx, draft=False, require_axes=[])
    verify_equal(type(outcome), preflight.Halt)
    verify_equal((outcome.reason, outcome.code), ("validator-config", code))
    verify_equal(outcome.detail, f"validator exit {rc}: {stderr}{tail}")


@pytest.mark.usefixtures("repo")
def test_pass_names_every_axis_the_validator_grammar_allows(scripts, monkeypatch):
    """An axis name with an uppercase letter or an underscore is read whole, not cut short."""
    preflight = scripts[2]
    ctx = preflight.detect_mod.detect(base=None)
    done = scripts[0].Completed(0, "[PASS] Reviewed-By: /review@code_quality,QA on abc\n", "")
    monkeypatch.setattr(preflight.common, "run", lambda *_args, **_kwargs: done)
    outcome = preflight.check_reviewed(ctx, draft=False, require_axes=[])
    verify_equal(type(outcome), preflight.Check)
    verify_equal((outcome.state, outcome.detail), ("PASS", "axes=code_quality,QA"))


@pytest.mark.usefixtures("real_validator")
def test_unknown_axis_verdict_is_blocked(repo, scripts, capsys):
    """A report row that says UNKNOWN cannot back a marker."""
    write_marker(repo, {**PASSING, "qa": "UNKNOWN"})
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    verify_equal(seen(code, lines, REPLAYS["unknown-verdict"]), REPLAYS["unknown-verdict"])


def test_validator_pass_that_names_no_axes_is_blocked(repo, real_validator, scripts, capsys):
    """Exit 0 with no axis list leaves review coverage unknown, so it is not a PASS."""
    write_marker(repo)
    real_validator.write_text('print("[PASS] ok")\n', encoding="utf-8")
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    verify_equal(seen(code, lines, REPLAYS["unknown-coverage"]), REPLAYS["unknown-coverage"])
    verify_equal([line for line in lines if "reviewed=PASS" in line], [])


@pytest.mark.usefixtures("real_validator")
def test_skipped_required_axis_is_blocked(repo, scripts, capsys):
    """A marker that omits an axis the caller requires is not verified."""
    write_marker(repo)
    code, lines = invoke(scripts[2], [*PREFLIGHT, "--require-axis", "security"], capsys)
    row = REPLAYS["skipped-required-step"]
    verify_equal(seen(code, lines, row), row)
    verify("security (declared: spec-compliance, analyst, correctness)" in "\n".join(lines))


@pytest.mark.usefixtures("real_validator")
def test_axis_no_policy_requires_stays_out_of_the_pass(repo, scripts, capsys):
    """With no --require-axis, a subset marker passes, and the PASS names only what it declares.

    The review skill is risk-selected, so the ship driver requires no axis by
    default (the ship skill's review-marker-resolution.md). The CHECK line is
    the coverage claim: an axis it does not name was not verified.
    """
    write_marker(repo, {"qa": "PASS"})
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    verify_equal(code, 0)
    verify_equal(values(lines, "CHECK")[1], "reviewed=PASS axes=qa")


@pytest.mark.usefixtures("real_validator")
def test_code_commit_after_the_review_is_blocked(repo, scripts, capsys):
    """A code commit that lands after the marker leaves HEAD without a review."""
    write_marker(repo)
    (repo / "tool.py").write_text("print(1)\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "feat: add tool")
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    row = REPLAYS["code-after-review"]
    verify_equal(seen(code, lines, row), row)
    verify(values(lines, "CHECK")[1].startswith("reviewed=FAIL "), str(lines))


@pytest.mark.usefixtures("real_validator")
def test_publish_without_review_is_refused(repo, body_file, scripts, capsys):
    """Skipping the review step, then calling publish, pushes nothing."""
    body = body_file(repo)
    code, lines = invoke(
        scripts[3], ["publish", "--title", TITLE, "--body-file", str(body)], capsys
    )
    verify_equal(seen(code, lines, REPLAYS["skipped-review"]), REPLAYS["skipped-review"])
    pushed = git(repo, f"--git-dir={repo.parent / 'remote.git'}", "branch", "--list", "feat/*")
    verify_equal(pushed, "")


@pytest.mark.usefixtures("real_validator")
@pytest.mark.parametrize("helper_exit", [1, 0], ids=["helper-exit-1", "helper-exit-0"])
def test_unavailable_codeql_result_is_blocked_and_named(repo, fakes, scripts, capsys, helper_exit):
    """A required CodeQL context that never reported fails the pipeline check by name.

    The checks helper exits 1 for this rollup. The second case gives the driver
    the same rollup with exit 0: the rollup alone still blocks.
    """
    write_marker(repo)
    head = git(repo, "rev-parse", "HEAD")
    pr = {
        "number": 9,
        "state": "OPEN",
        "url": "u",
        "baseRefName": "main",
        "author": {"login": "me"},
    }
    fakes.rule("gh", ["pr", "view"], {"stdout": json.dumps(pr)})
    fakes.rule("gh", ["api", "user"], {"stdout": "me\n"})
    binding = {
        "headRefName": "feat/ship-change",
        "headRefOid": head,
        "url": "https://github.com/o/r/pull/9",
    }
    fakes.rule("gh", ["pr", "view", "9"], {"stdout": json.dumps(binding)})

    checks = import_skill_script(
        "src/claude/skills/github/scripts/pr/get_pr_checks.py", "w7_replay_get_pr_checks"
    )
    reported = {
        "WorkflowEvent": None,
        "Name": "Validate PR",
        "Type": "CheckRun",
        "State": "COMPLETED",
        "Conclusion": "SUCCESS",
        "DetailsUrl": "",
        "WorkflowRunId": None,
        "WorkflowRunAttempt": None,
        "IsRequired": True,
        "IsPending": False,
        "IsPassing": True,
        "IsFailing": False,
    }
    data = checks.build_output(
        {"Number": 9, "HasChecks": True, "AllState": "SUCCESS", "Checks": [reported]},
        "o",
        "r",
        required_only=True,
        ruleset_contexts=["Validate PR", "CodeQL"],
    )
    verify_equal((data["MissingRequiredChecks"], data["RequiredState"]), (["CodeQL"], "FAILURE"))
    fakes.rule(
        "get_pr_checks",
        [],
        {"rc": helper_exit, "stdout": json.dumps({"Success": False, "Data": data}) + "\n"},
    )

    code, lines = invoke(scripts[2], ["--check", "pipeline", "--pr", "9"], capsys)
    row = REPLAYS["unavailable-codeql"]
    verify_equal(seen(code, lines, row), row)
    verify(values(lines, "CHECK")[0].startswith("pipeline=FAIL pr=9 required=FAILURE"), str(lines))


def test_every_replay_result_is_distinct():
    """No two replays read the same, and only the control succeeds."""
    verify_equal(len(set(REPLAYS.values())), len(REPLAYS))
    signatures = [(row.terminal, row.detail) for row in REPLAYS.values()]
    verify_equal(len(set(signatures)), len(signatures))
    for name, row in REPLAYS.items():
        others = [other.detail for key, other in REPLAYS.items() if key != name]
        verify(not any(row.detail in other or other in row.detail for other in others), name)
    verify_equal([name for name, row in REPLAYS.items() if row.code == 0], ["success"])
    verify_equal(
        [name for name, row in REPLAYS.items() if row.terminal.startswith("NEXT: ")], ["success"]
    )
