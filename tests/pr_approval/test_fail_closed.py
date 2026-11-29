"""Fail-closed regressions: each case here once let missing or ambiguous evidence through."""

from __future__ import annotations

import pytest

from scripts.pr_approval.engine import author_class
from scripts.pr_approval.policy import PolicyError, parse_policy
from scripts.pr_approval.registry import parse_registry
from scripts.pr_approval.snapshot import parse_snapshot
from tests.pr_approval.fixtures import (
    AGENT,
    APPROVER,
    AUTHOR,
    CHECK_APP,
    HUMAN,
    POLICY_TOML,
    REGISTRY_TOML,
    T1,
    T2,
    golden,
    review,
    run,
)

# Required-key cases: (section accessor, item factory with the key absent, key).
REQUIRED_KEY_CASES = [
    ("labels", lambda r: r["labels"]["items"], {"name": "documentation"}, "name"),
    (
        "required_checks",
        lambda r: r["checks"]["required"]["items"],
        {"context": "Validate PR", "app_id": CHECK_APP},
        "context",
    ),
    (
        "check_results",
        lambda r: r["checks"]["results"]["items"],
        {"context": "x", "app_id": CHECK_APP, "conclusion": "success", "head_sha": "a" * 40},
        "context",
    ),
    (
        "check_results",
        lambda r: r["checks"]["results"]["items"],
        {"context": "x", "app_id": CHECK_APP, "conclusion": "success", "head_sha": "a" * 40},
        "conclusion",
    ),
    (
        "check_results",
        lambda r: r["checks"]["results"]["items"],
        {"context": "x", "app_id": CHECK_APP, "conclusion": "success", "head_sha": "a" * 40},
        "head_sha",
    ),
    ("reviews", lambda r: r["reviews"]["items"], review(HUMAN, "APPROVED"), "reviewer_id"),
    ("reviews", lambda r: r["reviews"]["items"], review(HUMAN, "APPROVED"), "state"),
    ("reviews", lambda r: r["reviews"]["items"], review(HUMAN, "APPROVED"), "submitted_at"),
    (
        "files",
        lambda r: r["files"]["items"],
        {"path": "docs/a.md", "status": "modified", "binary": False},
        "path",
    ),
    (
        "files",
        lambda r: r["files"]["items"],
        {"path": "docs/a.md", "status": "modified", "binary": False},
        "status",
    ),
]


@pytest.mark.parametrize("how", ["missing", "null"])
@pytest.mark.parametrize(
    ("section", "items_of", "item", "key"),
    REQUIRED_KEY_CASES,
    ids=[f"{c[0]}.{c[3]}" for c in REQUIRED_KEY_CASES],
)
def test_missing_required_key_marks_section_incomplete(section, items_of, item, key, how) -> None:
    raw = golden()
    broken = dict(item)
    if how == "missing":
        del broken[key]
    else:
        broken[key] = None
    items_of(raw).append(broken)
    assert getattr(parse_snapshot(raw), section).complete is False


def test_nameless_label_holds_even_if_it_might_be_the_stop_label() -> None:
    raw = golden()
    raw["labels"]["items"].append({"color": "red"})
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert "EVIDENCE_INCOMPLETE" in decision.reasons


def test_alias_groups_merge_transitively_at_parse_time() -> None:
    text = REGISTRY_TOML + "\n[[aliases]]\nids = [1, 2]\n[[aliases]]\nids = [3, 4]\n"
    text += "[[aliases]]\nids = [2, 3]\n"
    registry = parse_registry(text.encode())
    assert registry.principal(1) == {1, 2, 3, 4}
    assert registry.principal(4) == {1, 2, 3, 4}
    assert len(registry.alias_groups) == 1


def test_transitive_alias_chain_between_author_and_approver_holds() -> None:
    chain = [[AUTHOR, 7], [7, 8], [8, APPROVER]]
    text = REGISTRY_TOML + "".join(f"\n[[aliases]]\nids = {ids}\n" for ids in chain)
    decision = run(golden(), registry_toml=text)
    assert decision.verdict == "HOLD"
    assert "SAME_IDENTITY" in decision.reasons


def test_required_check_without_app_id_holds() -> None:
    raw = golden()
    raw["checks"]["required"]["items"][0]["app_id"] = None
    raw["checks"]["results"]["items"][0]["app_id"] = CHECK_APP + 1
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert "REQUIRED_CHECK_UNBOUND" in decision.reasons


def test_required_check_with_missing_app_id_key_holds() -> None:
    raw = golden()
    del raw["checks"]["required"]["items"][0]["app_id"]
    assert "REQUIRED_CHECK_UNBOUND" in run(raw).reasons


def test_newest_first_changes_requested_beats_older_approval() -> None:
    raw = golden()
    raw["reviews"]["items"] = [
        review(HUMAN, "CHANGES_REQUESTED", T2),
        review(HUMAN, "APPROVED", T1),
    ]
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert "HUMAN_CHANGES_REQUESTED" in decision.reasons


def test_newest_first_approval_clears_older_veto() -> None:
    raw = golden()
    raw["reviews"]["items"] = [
        review(HUMAN, "APPROVED", T2),
        review(HUMAN, "CHANGES_REQUESTED", T1),
    ]
    assert run(raw).verdict == "WOULD_APPROVE"


def test_same_timestamp_tie_keeps_the_veto() -> None:
    raw = golden()
    raw["reviews"]["items"] = [
        review(HUMAN, "CHANGES_REQUESTED", T1),
        review(HUMAN, "APPROVED", T1),
    ]
    assert "HUMAN_CHANGES_REQUESTED" in run(raw).reasons


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-01-01 00:00:00",
        "2026-01-01T00:00:00+00:00",
        "2026-01-01T00:00:00.000Z",
        "2026-1-1T0:0:0Z",
        "2026-01-01T00:00:0٣Z",
        "20260101T000000Z",
        "2026/01/01T00:00:00Z",
        "2026-13-01T00:00:00Z",
        "2026-00-10T00:00:00Z",
        "2026-01-00T00:00:00Z",
        "2026-01-01T24:00:00Z",
        "2026-01-01T99:00:00Z",
        "2026-01-01T00:60:00Z",
        "2026-02-30T00:00:00Z",
        "",
        7,
    ],
)
def test_malformed_submitted_at_marks_reviews_incomplete(stamp: object) -> None:
    raw = golden()
    raw["reviews"]["items"] = [review(HUMAN, "APPROVED", stamp)]
    assert parse_snapshot(raw).reviews.complete is False
    assert "EVIDENCE_INCOMPLETE" in run(raw).reasons


def test_allow_rule_without_paths_is_rejected() -> None:
    text = POLICY_TOML.replace('paths = ["docs/runbooks/*.md", "docs/design/**/*.md"]\n', "")
    with pytest.raises(PolicyError, match="allow rule must declare 'paths'"):
        parse_policy(text.encode())


@pytest.mark.parametrize("value", ['""', "false", "{}", "0", "true", '"docs/**"', '[""]', "[1]"])
def test_extra_paths_must_be_a_list_of_non_empty_strings(value: str) -> None:
    text = POLICY_TOML.replace(
        'mode = "observe"\n', f'mode = "observe"\n[protected]\nextra_paths = {value}\n', 1
    )
    with pytest.raises(PolicyError, match="extra_paths"):
        parse_policy(text.encode())


def test_empty_extra_paths_list_is_accepted() -> None:
    text = POLICY_TOML.replace(
        'mode = "observe"\n', 'mode = "observe"\n[protected]\nextra_paths = []\n', 1
    )
    assert parse_policy(text.encode()).extra_protected_paths == ()


HOLD_LIMIT_SELECTORS = [
    "max_files = 5",
    "max_changed_lines = 5",
    "forbid_renames = true",
    "forbid_binary = true",
    "forbid_code_fences = true",
]


@pytest.mark.parametrize("selector", HOLD_LIMIT_SELECTORS)
def test_hold_rule_with_size_or_forbid_selector_is_rejected(selector: str) -> None:
    text = POLICY_TOML + (
        '\n[[rules]]\nid = "hold-big"\nmode = "observe"\neffect = "hold"\n'
        f'[rules.all]\npaths = ["docs/**"]\n{selector}\n'
    )
    with pytest.raises(PolicyError, match="hold rule cannot use"):
        parse_policy(text.encode())


def test_hold_rule_with_only_paths_and_author_class_still_fires() -> None:
    text = POLICY_TOML + (
        '\n[[rules]]\nid = "hold-docs"\nmode = "observe"\neffect = "hold"\n'
        '[rules.all]\npaths = ["docs/**"]\nauthor_class = "independent"\n'
    )
    decision = run(golden(), policy_toml=text)
    assert decision.reasons == ("HOLD_RULE",)
    assert decision.rule_id == "hold-docs"


def test_author_aliased_to_agent_account_is_not_independent() -> None:
    text = REGISTRY_TOML + f"\n[[aliases]]\nids = [{AUTHOR}, {AGENT}]\n"
    decision = run(golden(), registry_toml=text)
    assert decision.verdict == "HOLD"
    assert "AUTHOR_UNKNOWN" in decision.reasons


def test_author_aliased_to_unregistered_account_stays_independent() -> None:
    text = REGISTRY_TOML + f"\n[[aliases]]\nids = [{AUTHOR}, 9999]\n"
    assert run(golden(), registry_toml=text).verdict == "WOULD_APPROVE"


def test_author_principal_with_no_registered_member_is_unknown() -> None:
    text = REGISTRY_TOML + "\n[[aliases]]\nids = [8888, 9999]\n"
    raw = golden()
    raw["pull_request"]["author"]["id"] = 8888
    assert "AUTHOR_UNKNOWN" in run(raw, registry_toml=text).reasons


def test_agent_author_aliased_to_unregistered_account_is_agent() -> None:
    text = REGISTRY_TOML + f"\n[[aliases]]\nids = [{AGENT}, 9999]\n"
    raw = golden()
    raw["pull_request"]["author"]["id"] = 9999
    assert author_class(parse_snapshot(raw), parse_registry(text.encode())) == "agent"
    assert "AUTHOR_UNKNOWN" not in run(raw, registry_toml=text).reasons


@pytest.mark.parametrize("stamp", ["2028-02-29T12:00:00Z", "2026-12-31T23:59:59Z"])
def test_valid_submitted_at_keeps_reviews_complete(stamp: str) -> None:
    raw = golden()
    raw["reviews"]["items"] = [review(HUMAN, "COMMENTED", stamp)]
    assert parse_snapshot(raw).reviews.complete is True


@pytest.mark.parametrize("stamp", ["2026-02-29T12:00:00Z", "2026-01-01T00:00:60Z"])
def test_impossible_submitted_at_marks_reviews_incomplete(stamp: str) -> None:
    raw = golden()
    raw["reviews"]["items"] = [review(HUMAN, "COMMENTED", stamp)]
    assert parse_snapshot(raw).reviews.complete is False


def test_pending_review_without_submitted_at_stays_complete() -> None:
    raw = golden()
    pending = review(HUMAN, "PENDING")
    del pending["submitted_at"]
    nulled = review(APPROVER + 1, "PENDING", None)
    raw["reviews"]["items"].extend([pending, nulled])
    assert parse_snapshot(raw).reviews.complete is True
    decision = run(raw)
    assert decision.verdict == run(golden()).verdict == "WOULD_APPROVE"
    assert decision.reasons == run(golden()).reasons


def test_pending_review_never_clears_a_veto() -> None:
    raw = golden()
    pending = review(HUMAN, "PENDING")
    del pending["submitted_at"]
    raw["reviews"]["items"] = [review(HUMAN, "CHANGES_REQUESTED", T1), pending]
    assert "HUMAN_CHANGES_REQUESTED" in run(raw).reasons


@pytest.mark.parametrize("state", ["APPROVED", "CHANGES_REQUESTED", "COMMENTED", "DISMISSED"])
def test_non_pending_review_without_submitted_at_stays_incomplete(state: str) -> None:
    raw = golden()
    item = review(HUMAN, state)
    del item["submitted_at"]
    raw["reviews"]["items"].append(item)
    assert parse_snapshot(raw).reviews.complete is False


def test_pending_review_with_malformed_submitted_at_stays_incomplete() -> None:
    raw = golden()
    raw["reviews"]["items"].append(review(HUMAN, "PENDING", "2026-13-01T00:00:00Z"))
    assert parse_snapshot(raw).reviews.complete is False


def test_hold_rule_without_paths_matches_on_author_class_alone() -> None:
    text = POLICY_TOML + (
        '\n[[rules]]\nid = "hold-independent"\nmode = "observe"\neffect = "hold"\n'
        '[rules.all]\nauthor_class = "independent"\n'
    )
    decision = run(golden(), policy_toml=text)
    assert decision.reasons == ("HOLD_RULE",)
    assert decision.rule_id == "hold-independent"
