"""Evidence identity, file counts, and classifier ID type: each must fail closed."""

from __future__ import annotations

import pytest

from scripts.pr_approval.policy import PolicyError, parse_policy
from tests.pr_approval.fixtures import POLICY_TOML, golden, run


def test_golden_still_would_approve() -> None:
    assert run(golden()).verdict == "WOULD_APPROVE"


@pytest.mark.parametrize(
    ("section", "key"),
    [
        ("repository", "default_branch_sha"),
        ("pull_request", "base_sha"),
        ("pull_request", "merge_base_sha"),
    ],
)
@pytest.mark.parametrize("missing", ["drop", "null"])
def test_missing_identity_sha_holds(section: str, key: str, missing: str) -> None:
    raw = golden()
    if missing == "drop":
        del raw[section][key]
    else:
        raw[section][key] = None
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert "EVIDENCE_INCOMPLETE" in decision.reasons


@pytest.mark.parametrize(("additions", "deletions"), [(150, -100), (-1, 0), (0, -1)])
def test_negative_line_count_holds(additions: int, deletions: int) -> None:
    raw = golden()
    raw["files"]["items"][0].update(additions=additions, deletions=deletions)
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert "FILES_INCOMPLETE" in decision.reasons


def test_zero_line_counts_stay_valid() -> None:
    raw = golden()
    raw["files"]["items"][0].update(additions=0, deletions=0)
    assert "FILES_INCOMPLETE" not in run(raw).reasons


CLASSIFY_TEMPLATE = """
[[rules]]
id = "design-residue"
mode = "observe"
effect = "classify"
classifier = {value}
[rules.all]
paths = ["docs/design/**/*.md"]
"""


@pytest.mark.parametrize("value", ['["docs-prose-residue"]', "1", "true", '{ id = "x" }'])
def test_non_string_classifier_is_rejected(value: str) -> None:
    text = POLICY_TOML + CLASSIFY_TEMPLATE.format(value=value)
    with pytest.raises(PolicyError, match="classifier"):
        parse_policy(text.encode())


def test_known_string_classifier_is_accepted() -> None:
    text = POLICY_TOML + CLASSIFY_TEMPLATE.format(value='"docs-prose-residue"')
    assert parse_policy(text.encode()).rules[-1].classifier == "docs-prose-residue"
