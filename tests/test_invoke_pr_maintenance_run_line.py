"""The command that invoke_pr_maintenance.py prints must select the full review procedure.

The retired pr-review skill ran the review procedure for a bare PR number. The merged
pr-comment-responder skill needs each PR written as "PR <number>" and a request for the
merge verdict, or a single PR skips the completion gate.
"""

from __future__ import annotations

import pytest

from scripts.invoke_pr_maintenance import MaintenanceResults, print_summary


def _action(number: int) -> dict[str, int | str]:
    return {"number": number, "reason": "r", "category": "agent-controlled"}


def test_run_line_names_each_pr_and_asks_for_the_merge_verdict(capsys) -> None:
    results = MaintenanceResults(total_prs=2, action_required=[_action(1), _action(2)])
    print_summary(results)
    out = capsys.readouterr().out
    expected = (
        "Run: /pr-comment-responder PR 1, PR 2: "
        "answer the review comments and give the merge verdict"
    )
    if expected not in out:
        pytest.fail(out)


def test_run_line_never_uses_a_bare_number(capsys) -> None:
    results = MaintenanceResults(total_prs=1, action_required=[_action(1234)])
    print_summary(results)
    out = capsys.readouterr().out
    if "/pr-comment-responder 1234" in out:
        pytest.fail(out)
