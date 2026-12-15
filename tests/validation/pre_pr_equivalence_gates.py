"""Gate table for ``test_pre_pr_jobs_equivalence.py``.

A ``pre_pr_pool`` worker imports its gate table by module name, so the table
lives here and not in the test. The rows are real ``pre_pr_sequence._Gate``
rows, one for each way a gate ends and each way the loop skips one, so the
serial run and the pooled run are compared on every branch of the runner.

A row that prints from a child process captures the child's output and prints
it, as the real gates do through ``subprocess_runner``.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from scripts.validation.evidence import CheckOutcome

# Import the way production imports (issue #2223): the runner catches
# ``checks_common.MissingScriptSkip`` by the class this name resolves to.
_VALIDATION_DIR = Path(__file__).resolve().parents[2] / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))
import checks_common
import pre_pr_sequence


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


def _fails_with_false(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("finding on stdout")
    print("warning on stderr", file=sys.stderr)
    return False


def _raises(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("before the raise")
    raise ValueError("the validator raised")


def _has_no_script(_repo_root: Path, _args: argparse.Namespace) -> bool:
    raise checks_common.MissingScriptSkip("scripts/gone.py is absent")


def _prints_what_a_child_printed(_repo_root: Path, _args: argparse.Namespace) -> bool:
    child = subprocess.run(
        [sys.executable, "-c", "print('line from a child process')"],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    print(child.stdout, end="")
    return False


def _must_not_run(_repo_root: Path, _args: argparse.Namespace) -> bool:
    raise AssertionError("the loop skips this gate, so nothing may run it")


_Gate = pre_pr_sequence._Gate

GATES = (
    _Gate("Passes", _passes),
    _Gate("Passes With An Outcome", _passes_with_an_outcome),
    _Gate("Fails With An Outcome", _fails_with_an_outcome),
    _Gate("Already Run", _must_not_run, already_run_by="some-pre-push-job"),
    _Gate("Fails With False", _fails_with_false),
    _Gate("Raises", _raises),
    _Gate("Has No Script", _has_no_script),
    _Gate("Skipped When Quick", _passes, skip_when_quick=True),
    _Gate("Prints What A Child Printed", _prints_what_a_child_printed),
    _Gate("Owned By CI", _must_not_run, ci_owned_by="some.yml some-job"),
    _Gate("Passes Last", _passes),
)

#: Rows the pre-push hook defers. Outside the hook they run and raise.
DEFERRED = ("Already Run", "Owned By CI")

REGISTRY = (__name__, "GATES")
