"""Fail-closed replays through the ship driver (v0.7.0 gap closure, workstream W7).

Each test injects one failure and runs ``ship_preflight.py`` or ``ship_pr.py``
to its terminal line. The review-marker validator is the real script. It runs
as a child process against a real marker commit in a ``tmp_path`` git repo.
``gh`` and the checks helper stay the fakes from ``conftest.py``, so no test
reaches a host. The CodeQL replay builds its rollup with the real
``build_output`` and ``_exit_code`` of ``get_pr_checks.py``.

``REPLAYS`` holds the result a user reads for each failure. Each replay test
asserts its observed result against its row, and
``test_every_replay_result_is_distinct`` asserts no two rows read the same.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.skills.claude_skills_import import import_skill_script
from tests.skills.ship.conftest import git
from tests.skills.ship.ship_helpers import TITLE, invoke, values

GITHUB = "https://github.com/rjmurillo/ai-agents.git"
REVIEW = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "review"
LOW_RISK_AXES = ("spec-compliance", "analyst", "correctness")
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
    "skipped-review": Replay(1, "STOP: head-not-reviewed", "changes files"),
    "unavailable-codeql": Replay(1, "STOP: check-failed pipeline", "missing=CodeQL"),
}


@pytest.fixture
def real_validator(fakes) -> Path:
    """Put the real marker validator, and the axis names it reads, in the fake skill tree."""
    target = fakes.skills / "review"
    validator = target / "scripts" / "validate_review_marker.py"
    shutil.copyfile(REVIEW / "scripts" / "validate_review_marker.py", validator)
    shutil.copytree(REVIEW / "references", target / "references")
    return validator


@pytest.fixture
def repo(make_repo, fakes, real_validator) -> Path:
    """A GitHub owner checkout with one low-risk docs commit and no open PR."""
    root = make_repo(GITHUB)
    fakes.no_pr_github()
    (root / "notes.md").write_text("A low-risk docs change.\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "docs: add notes")
    return root


def write_marker(
    root: Path,
    validator: Path,
    axes: tuple[str, ...] = LOW_RISK_AXES,
    *,
    rows: dict[str, str] | None = None,
    report: bool = True,
) -> None:
    """Write the marker commit as the review skill's marker-and-no-task.md write steps say."""
    tip = git(root, "rev-parse", "HEAD")
    verdicts = rows if rows is not None else dict.fromkeys(axes, "PASS")
    block = [
        "--- review report ---",
        f"Reviewed-SHA: {tip}",
        *(f"{axis}: {verdict}" for axis, verdict in verdicts.items()),
        "--- end review report ---",
    ]
    scratch = root.parent / "marker"
    scratch.mkdir(exist_ok=True)
    report_file = scratch / "report.txt"
    report_file.write_text("\n".join(block) + "\n", encoding="utf-8")
    digest = subprocess.run(
        [sys.executable, "-I", str(validator), "--digest", str(report_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    ).stdout.strip()
    message = ["review: /review PASS marker", ""]
    if report:
        message += [*block, ""]
    message.append(f"Reviewed-By: /review@{','.join(axes)} on {tip}")
    if report:
        message.append(f"Review-Artifact: {digest}")
    message_file = scratch / "marker-message.txt"
    message_file.write_text("\n".join(message) + "\n", encoding="utf-8")
    git(root, "commit", "-q", "--allow-empty", "-F", str(message_file))


def seen(code: int, lines: list[str], replay: Replay) -> Replay:
    """Return the run as a ``Replay``: equal to ``replay`` only when all three parts match."""
    terminal = lines[-1][: len(replay.terminal)]
    detail = replay.detail if any(replay.detail in line for line in lines) else ""
    return Replay(code, terminal, detail)


def test_valid_low_risk_change_completes(repo, real_validator, scripts, capsys):
    """The control: a reviewed docs change clears preflight, so good work is not blocked."""
    write_marker(repo, real_validator)
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert seen(code, lines, REPLAYS["success"]) == REPLAYS["success"], lines
    assert values(lines, "CHECK") == [
        "tree=clean",
        "reviewed=PASS axes=spec-compliance,analyst,correctness",
        "pipeline=DEFERRED no open PR yet",
    ]


def test_missing_review_report_is_blocked(repo, real_validator, scripts, capsys):
    """A bare Reviewed-By trailer with no report block never reads as reviewed."""
    write_marker(repo, real_validator, report=False)
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert (
        seen(code, lines, REPLAYS["missing-review-report"]) == REPLAYS["missing-review-report"]
    ), lines
    assert values(lines, "CHECK")[1].startswith("reviewed=FAIL ")


@pytest.mark.skipif(os.name == "nt", reason="SIGKILL is POSIX only")
def test_killed_validator_child_is_blocked_and_named(repo, real_validator, scripts, capsys):
    """A validator the kernel kills returns no verdict, and the STOP line says it was killed."""
    write_marker(repo, real_validator)
    real_validator.write_text(
        "import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n", encoding="utf-8"
    )
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert seen(code, lines, REPLAYS["killed-child"]) == REPLAYS["killed-child"], lines
    assert not any(line.startswith("CHECK: reviewed=") for line in lines)


@pytest.mark.parametrize(("rc", "name"), [(-9, "SIGKILL"), (-15, "SIGTERM"), (-250, "unknown")])
def test_validator_killed_by_a_signal_stops_exit_3(repo, scripts, monkeypatch, rc, name):
    """A killed validator returns no verdict: an external STOP that names the signal."""
    preflight = scripts[2]
    ctx = preflight.detect_mod.detect(base=None)
    done = scripts[0].Completed(rc, "", "")
    monkeypatch.setattr(preflight.common, "run", lambda *_args, **_kwargs: done)
    outcome = preflight.check_reviewed(ctx, False, [])
    assert isinstance(outcome, preflight.Halt)
    assert (outcome.reason, outcome.code) == ("validator-config", 3)
    assert outcome.detail == f"validator killed by signal {-rc} ({name}); no review verdict"


def test_unknown_axis_verdict_is_blocked(repo, real_validator, scripts, capsys):
    """A report row that says UNKNOWN cannot back a marker."""
    axes = (*LOW_RISK_AXES, "qa")
    write_marker(
        repo, real_validator, axes, rows={**dict.fromkeys(LOW_RISK_AXES, "PASS"), "qa": "UNKNOWN"}
    )
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert seen(code, lines, REPLAYS["unknown-verdict"]) == REPLAYS["unknown-verdict"], lines


def test_validator_pass_that_names_no_axes_is_blocked(repo, real_validator, scripts, capsys):
    """Exit 0 with no axis list leaves review coverage unknown, so it is not a PASS."""
    write_marker(repo, real_validator)
    real_validator.write_text('print("[PASS] ok")\n', encoding="utf-8")
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert seen(code, lines, REPLAYS["unknown-coverage"]) == REPLAYS["unknown-coverage"], lines
    assert not any("reviewed=PASS" in line for line in lines)


def test_skipped_required_axis_is_blocked(repo, real_validator, scripts, capsys):
    """A marker that omits an axis the caller requires is not verified."""
    write_marker(repo, real_validator)
    code, lines = invoke(scripts[2], [*PREFLIGHT, "--require-axis", "security"], capsys)
    assert (
        seen(code, lines, REPLAYS["skipped-required-step"]) == REPLAYS["skipped-required-step"]
    ), lines
    assert "security (declared: spec-compliance, analyst, correctness)" in "\n".join(lines)


def test_axis_no_policy_requires_stays_out_of_the_pass(repo, real_validator, scripts, capsys):
    """With no --require-axis, a subset marker passes, and the PASS names only what it declares.

    The review skill is risk-selected, so the ship driver requires no axis by
    default (the ship skill's review-marker-resolution.md). The CHECK line is
    the coverage claim: an axis it does not name was not verified.
    """
    write_marker(repo, real_validator, ("qa",))
    code, lines = invoke(scripts[2], list(PREFLIGHT), capsys)
    assert code == 0
    assert values(lines, "CHECK")[1] == "reviewed=PASS axes=qa"


def test_publish_without_review_is_refused(repo, body_file, scripts, capsys):
    """Skipping the review step, then calling publish, pushes nothing."""
    body = body_file(repo)
    code, lines = invoke(
        scripts[3], ["publish", "--title", TITLE, "--body-file", str(body)], capsys
    )
    assert seen(code, lines, REPLAYS["skipped-review"]) == REPLAYS["skipped-review"], lines
    remote = subprocess.run(
        ["git", f"--git-dir={repo.parent / 'remote.git'}", "branch", "--list", "feat/*"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    assert remote.stdout.strip() == ""


def test_unavailable_codeql_result_is_blocked_and_named(
    repo, real_validator, fakes, scripts, capsys
):
    """A required CodeQL context that never reported fails the pipeline check by name."""
    write_marker(repo, real_validator)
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
    assert data["MissingRequiredChecks"] == ["CodeQL"]
    assert data["RequiredState"] == "FAILURE"
    helper_exit = checks._exit_code(data, False, False)
    assert helper_exit == 1
    fakes.rule(
        "get_pr_checks",
        [],
        {"rc": helper_exit, "stdout": json.dumps({"Success": False, "Data": data}) + "\n"},
    )

    code, lines = invoke(scripts[2], ["--check", "pipeline", "--pr", "9"], capsys)
    assert seen(code, lines, REPLAYS["unavailable-codeql"]) == REPLAYS["unavailable-codeql"], lines
    assert values(lines, "CHECK")[0].startswith("pipeline=FAIL pr=9 required=FAILURE")


def test_every_replay_result_is_distinct():
    """No two replays read the same, and only the control succeeds."""
    assert len(set(REPLAYS.values())) == len(REPLAYS)
    signatures = [(row.terminal, row.detail) for row in REPLAYS.values()]
    assert len(set(signatures)) == len(signatures)
    for name, row in REPLAYS.items():
        others = [other.detail for key, other in REPLAYS.items() if key != name]
        assert not any(row.detail in other or other in row.detail for other in others), name
    assert [name for name, row in REPLAYS.items() if row.code == 0] == ["success"]
    assert [name for name, row in REPLAYS.items() if row.terminal.startswith("NEXT: ")] == [
        "success"
    ]
