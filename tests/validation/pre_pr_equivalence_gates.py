"""Gate table for ``test_pre_pr_jobs_equivalence.py``.

A ``pre_pr_pool`` worker imports its gate table by module name, so the table
lives here and not in the test. The rows are real ``pre_pr_sequence.Gate``
rows, one for each way a gate ends and each way the loop skips one, so the
serial run and the pooled run are compared on every branch of the runner.

A row that prints from a child process captures the child's output and prints
it, as the real gates do through ``subprocess_runner``.
"""

from __future__ import annotations

import sys
from pathlib import Path

from scripts.validation.evidence import CheckOutcome
from scripts.validation.subprocess_runner import run_subprocess

# Import the way production imports (issue #2223): the runner catches
# ``checks_common.MissingScriptSkip`` by the class this name resolves to.
_VALIDATION_DIR = Path(__file__).resolve().parents[2] / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
from typing import TYPE_CHECKING

import checks_common
import pre_pr_sequence

if TYPE_CHECKING:
    import argparse


def _passes(repo_root: Path, _args: argparse.Namespace) -> bool:
    print(f"[OK] scanned {repo_root.name}")
    return True


def _passes_with_an_outcome(_repo_root: Path, _args: argparse.Namespace) -> CheckOutcome:
    return CheckOutcome.passed("Passes With An Outcome", revision="HEAD", scope="one file")


def _fails_with_an_outcome(_repo_root: Path, _args: argparse.Namespace) -> CheckOutcome:
    print("docs/probe.md:3 finding")
    return CheckOutcome.failed(
        "Fails With An Outcome", reason="legacy.boolean_contract", detail="one finding"
    )


def _fails_with_counts(_repo_root: Path, _args: argparse.Namespace) -> CheckOutcome:
    return CheckOutcome.failed(
        "Fails With Counts",
        reason="legacy.boolean_contract",
        examined=FAILS_WITH_COUNTS[0],
        findings=FAILS_WITH_COUNTS[1],
        detail="two findings in seven files",
    )


def _fails_with_false(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("finding on stdout")
    print("warning on stderr", file=sys.stderr)
    return False


def _raises(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("before the raise")
    message = "the validator raised"
    raise ValueError(message)


def _has_no_script(_repo_root: Path, _args: argparse.Namespace) -> bool:
    message = "scripts/gone.py is absent"
    raise checks_common.MissingScriptSkip(message)


def _prints_what_a_child_printed(_repo_root: Path, _args: argparse.Namespace) -> bool:
    status, stdout, stderr = run_subprocess(
        [sys.executable, "-c", "print('line from a child process')"], timeout=60
    )
    if status:
        raise RuntimeError(stderr)
    print(stdout, end="")
    return False


def _must_not_run(_repo_root: Path, _args: argparse.Namespace) -> bool:
    message = "the loop skips this gate, so nothing may run it"
    raise AssertionError(message)


_Gate = pre_pr_sequence.Gate

GATES = (
    _Gate("Passes", _passes),
    _Gate("Passes With An Outcome", _passes_with_an_outcome),
    _Gate("Fails With An Outcome", _fails_with_an_outcome),
    _Gate("Fails With Counts", _fails_with_counts),
    _Gate("Already Run", _must_not_run, already_run_by="some-pre-push-job"),
    _Gate("Fails With False", _fails_with_false),
    _Gate("Raises", _raises),
    _Gate("Has No Script", _has_no_script),
    _Gate("Skipped When Quick", _passes, skip_when_quick=True),
    _Gate("Prints What A Child Printed", _prints_what_a_child_printed),
    _Gate("Owned By CI", _must_not_run, ci_owned_by="some.yml some-job"),
    _Gate("Passes Last", _passes),
)

#: The examined count and the finding count of the ``Fails With Counts`` row.
FAILS_WITH_COUNTS = (7, 2)

#: Rows the pre-push hook defers. Outside the hook they run and raise.
DEFERRED = ("Already Run", "Owned By CI")

REGISTRY = (__name__, "GATES")
