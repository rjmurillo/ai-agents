"""Engine tests: one golden WOULD_APPROVE, then one mutation per condition."""

from __future__ import annotations

import pytest

from tests.pr_approval.fixtures import (
    AGENT,
    APPROVER,
    BOT,
    CHECK_APP,
    HEAD,
    HUMAN,
    POLICY_TOML,
    REGISTRY_TOML,
    golden,
    run,
)


def _file(raw: dict) -> dict:
    return raw["files"]["items"][0]


def test_golden_would_approve() -> None:
    decision = run(golden())
    assert decision.verdict == "WOULD_APPROVE"
    assert decision.rule_id == "docs-prose-only"
    assert decision.reasons == ("RULE_MATCHED",)
    assert decision.mode == "observe"
    assert decision.head_sha == HEAD
    assert decision.policy_commit == "b" * 40
    assert len(decision.policy_digest) == 64
    assert len(decision.evidence_fingerprint) == 64


def _mutate_state(raw, key, value):
    raw["pull_request"][key] = value


HARD_STOP_CASES = [
    ("closed", lambda r: _mutate_state(r, "state", "closed"), "PR_NOT_OPEN"),
    ("draft", lambda r: _mutate_state(r, "draft", True), "DRAFT"),
    ("draft missing", lambda r: r["pull_request"].pop("draft"), "DRAFT"),
    ("other base", lambda r: _mutate_state(r, "base_ref", "release"), "BASE_NOT_DEFAULT"),
    ("fork", lambda r: _mutate_state(r, "head_repository_id", 999), "FORK"),
    ("conflict", lambda r: _mutate_state(r, "mergeable", "CONFLICTING"), "MERGE_CONFLICT"),
    ("mergeable unknown", lambda r: _mutate_state(r, "mergeable", "UNKNOWN"), "MERGEABLE_UNKNOWN"),
    ("mergeable garbage", lambda r: _mutate_state(r, "mergeable", "maybe"), "MERGEABLE_UNKNOWN"),
    ("stop label", lambda r: r["labels"]["items"].append({"name": "approval:stop"}), "STOP_LABEL"),
    ("repo stop", lambda r: r["stops"].update(repository=True), "REPO_STOP"),
    ("repo stop unreadable", lambda r: r.pop("stops"), "REPO_STOP"),
    ("workflow edit", lambda r: _file(r).update(path=".github/workflows/ci.yml"), "POLICY_EDIT"),
    (
        "policy edit",
        lambda r: _file(r).update(path=".github/pr-approval-policy.toml"),
        "POLICY_EDIT",
    ),
    (
        "registry edit",
        lambda r: _file(r).update(path=".github/pr-approval-registry.toml"),
        "POLICY_EDIT",
    ),
    (
        "policy code edit",
        lambda r: _file(r).update(path="scripts/pr_approval/engine.py"),
        "POLICY_EDIT",
    ),
    ("codeowners file", lambda r: _file(r).update(path=".github/CODEOWNERS"), "PROTECTED_PATH"),
    ("hooks", lambda r: _file(r).update(path=".githooks/pre-push"), "PROTECTED_PATH"),
    ("env file", lambda r: _file(r).update(path="docs/design/.env"), "PROTECTED_PATH"),
    (
        "codeowners path",
        lambda r: _file(r).update(path="scripts/validation/x.py"),
        "CODEOWNERS_PATH",
    ),
    (
        "codeowners old path on rename",
        lambda r: _file(r).update(previous_path="scripts/validation/x.md", status="renamed"),
        "CODEOWNERS_PATH",
    ),
    ("author missing", lambda r: r["pull_request"]["author"].pop("id"), "AUTHOR_UNKNOWN"),
    (
        "author unregistered",
        lambda r: r["pull_request"]["author"].update(id=6006),
        "AUTHOR_UNKNOWN",
    ),
    (
        "author is approver",
        lambda r: r["pull_request"]["author"].update(id=APPROVER),
        "SAME_IDENTITY",
    ),
    (
        "human changes requested",
        lambda r: r["reviews"]["items"].append(
            {"reviewer_id": HUMAN, "state": "CHANGES_REQUESTED"}
        ),
        "HUMAN_CHANGES_REQUESTED",
    ),
    (
        "unknown reviewer veto counts as human",
        lambda r: r["reviews"]["items"].append({"state": "CHANGES_REQUESTED"}),
        "HUMAN_CHANGES_REQUESTED",
    ),
    (
        "bot changes requested",
        lambda r: r["reviews"]["items"].append({"reviewer_id": BOT, "state": "CHANGES_REQUESTED"}),
        "BOT_CHANGES_REQUESTED",
    ),
    (
        "comment does not clear veto",
        lambda r: r["reviews"]["items"].extend(
            [
                {"reviewer_id": HUMAN, "state": "CHANGES_REQUESTED"},
                {"reviewer_id": HUMAN, "state": "COMMENTED"},
            ]
        ),
        "HUMAN_CHANGES_REQUESTED",
    ),
    (
        "dismissed later approval leaves earlier veto",
        lambda r: r["reviews"]["items"].extend(
            [
                {"reviewer_id": HUMAN, "state": "CHANGES_REQUESTED"},
                {"reviewer_id": HUMAN, "state": "DISMISSED"},
            ]
        ),
        "HUMAN_CHANGES_REQUESTED",
    ),
    (
        "unknown review state",
        lambda r: r["reviews"]["items"].append({"reviewer_id": HUMAN, "state": "SUPER_APPROVED"}),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "unresolved threads",
        lambda r: r["review_threads"].update(unresolved=1),
        "UNRESOLVED_THREADS",
    ),
    (
        "threads incomplete",
        lambda r: r["review_threads"].update(complete=False),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "threads count missing",
        lambda r: r["review_threads"].pop("unresolved"),
        "EVIDENCE_INCOMPLETE",
    ),
    ("reviews incomplete", lambda r: r["reviews"].update(complete=False), "EVIDENCE_INCOMPLETE"),
    ("labels incomplete", lambda r: r["labels"].update(complete=False), "EVIDENCE_INCOMPLETE"),
    ("labels not a list", lambda r: r["labels"].update(items="x"), "EVIDENCE_INCOMPLETE"),
    (
        "required checks incomplete",
        lambda r: r["checks"]["required"].update(complete=False),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "check results incomplete",
        lambda r: r["checks"]["results"].update(complete=False),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "check neutral",
        lambda r: r["checks"]["results"]["items"][0].update(conclusion="neutral"),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "check skipped",
        lambda r: r["checks"]["results"]["items"][0].update(conclusion="skipped"),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "check on old head",
        lambda r: r["checks"]["results"]["items"][0].update(head_sha="e" * 40),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "check from other publisher",
        lambda r: r["checks"]["results"]["items"][0].update(app_id=CHECK_APP + 1),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "same publisher failure beside success",
        lambda r: r["checks"]["results"]["items"].append(
            {
                "context": "Validate PR",
                "app_id": CHECK_APP,
                "conclusion": "failure",
                "head_sha": HEAD,
            }
        ),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "check missing",
        lambda r: r["checks"]["results"].update(items=[]),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    (
        "required context unnamed",
        lambda r: r["checks"]["required"]["items"].append({"app_id": CHECK_APP}),
        "REQUIRED_CHECK_NOT_GREEN",
    ),
    ("files incomplete", lambda r: r["files"].update(complete=False), "FILES_INCOMPLETE"),
    ("no files", lambda r: r["files"].update(items=[]), "FILES_INCOMPLETE"),
    ("file status unknown", lambda r: _file(r).update(status="mystery"), "FILES_INCOMPLETE"),
    ("file additions missing", lambda r: _file(r).pop("additions"), "FILES_INCOMPLETE"),
    ("binary flag missing", lambda r: _file(r).pop("binary"), "FILES_INCOMPLETE"),
    ("patch absent", lambda r: _file(r).update(patch_present=False), "PATCH_MISSING"),
    ("repo id missing", lambda r: r["repository"].pop("id"), "EVIDENCE_INCOMPLETE"),
]


@pytest.mark.parametrize(
    ("name", "mutate", "reason"), HARD_STOP_CASES, ids=[c[0] for c in HARD_STOP_CASES]
)
def test_hard_stop_holds(name: str, mutate, reason: str) -> None:
    raw = golden()
    mutate(raw)
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert reason in decision.reasons


def test_approval_from_same_reviewer_clears_veto() -> None:
    raw = golden()
    raw["reviews"]["items"] = [
        {"reviewer_id": HUMAN, "state": "CHANGES_REQUESTED"},
        {"reviewer_id": HUMAN, "state": "APPROVED"},
    ]
    assert run(raw).verdict == "WOULD_APPROVE"


def test_dismissed_veto_does_not_count() -> None:
    raw = golden()
    raw["reviews"]["items"] = [{"reviewer_id": HUMAN, "state": "DISMISSED"}]
    assert run(raw).verdict == "WOULD_APPROVE"


def test_alias_of_approver_is_same_identity() -> None:
    registry = REGISTRY_TOML + "\n[[aliases]]\nids = [1001, 2002]\n"
    decision = run(golden(), registry_toml=registry)
    assert "SAME_IDENTITY" in decision.reasons


def test_author_in_both_classes_is_unknown() -> None:
    registry = REGISTRY_TOML.replace(
        "agent_accounts = [{ id = 5005 }]", "agent_accounts = [{ id = 1001 }]"
    )
    assert "AUTHOR_UNKNOWN" in run(golden(), registry_toml=registry).reasons


def test_empty_approver_principals_hold() -> None:
    registry = REGISTRY_TOML.replace(
        'approver_principals = [{ id = 2002, login = "approver-app" }]', ""
    )
    assert "APPROVER_UNCONFIGURED" in run(golden(), registry_toml=registry).reasons


def test_missing_codeowners_holds() -> None:
    assert "EVIDENCE_INCOMPLETE" in run(golden(), codeowners=None).reasons


def test_policy_extra_paths_add_protection() -> None:
    policy = POLICY_TOML.replace(
        'mode = "observe"\n', 'mode = "observe"\n[protected]\nextra_paths = ["docs/design/**"]\n', 1
    )
    assert "PROTECTED_PATH" in run(golden(), policy_toml=policy).reasons


RULE_CASES = [
    ("agent author", lambda r: r["pull_request"]["author"].update(id=AGENT)),
    ("path outside allowlist", lambda r: _file(r).update(path="docs/faq.md")),
    ("nested runbook", lambda r: _file(r).update(path="docs/runbooks/sub/x.md")),
    ("non-markdown", lambda r: _file(r).update(path="docs/design/x.py")),
    ("case differs", lambda r: _file(r).update(path="Docs/design/x.md")),
    ("too many lines", lambda r: _file(r).update(additions=99, deletions=2)),
    ("rename", lambda r: _file(r).update(status="renamed", previous_path="docs/design/old.md")),
    (
        "copy",
        lambda r: _file(r).update(status="copied", previous_path="docs/design/src.md"),
    ),
    ("binary", lambda r: _file(r).update(binary=True)),
    ("code fence", lambda r: _file(r).update(touches_code_fence=True)),
    ("code fence unknown", lambda r: _file(r).pop("touches_code_fence")),
]


@pytest.mark.parametrize(("name", "mutate"), RULE_CASES, ids=[c[0] for c in RULE_CASES])
def test_rule_condition_no_match(name: str, mutate) -> None:
    raw = golden()
    mutate(raw)
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert decision.reasons == ("NO_MATCH",)


def test_too_many_files_no_match() -> None:
    raw = golden()
    base = _file(raw)
    raw["files"]["items"] = [
        {**base, "path": f"docs/design/f{i}.md", "additions": 1, "deletions": 0} for i in range(6)
    ]
    assert run(raw).reasons == ("NO_MATCH",)


def test_five_files_at_limit_still_match() -> None:
    raw = golden()
    base = _file(raw)
    raw["files"]["items"] = [
        {**base, "path": f"docs/design/f{i}.md", "additions": 20, "deletions": 0} for i in range(5)
    ]
    assert run(raw).verdict == "WOULD_APPROVE"


def test_removed_file_still_matches() -> None:
    raw = golden()
    _file(raw).update(status="removed", additions=0, deletions=8)
    assert run(raw).verdict == "WOULD_APPROVE"


def test_file_path_missing_holds() -> None:
    raw = golden()
    _file(raw).pop("path")
    assert "FILES_INCOMPLETE" in run(raw).reasons


def test_unknown_identity_comment_is_ignored() -> None:
    raw = golden()
    raw["reviews"]["items"] = [{"state": "COMMENTED"}]
    assert run(raw).verdict == "WOULD_APPROVE"


def _required(raw: dict) -> dict:
    return raw["checks"]["required"]["items"][0]


def _result(raw: dict) -> dict:
    return raw["checks"]["results"]["items"][0]


TYPE_AND_PATH_CASES = [
    (
        "string app_id with other publisher",
        lambda r: (_required(r).update(app_id="15368"), _result(r).update(app_id=1)),
        "EVIDENCE_INCOMPLETE",
    ),
    ("result app_id string", lambda r: _result(r).update(app_id="15368"), "EVIDENCE_INCOMPLETE"),
    ("result conclusion number", lambda r: _result(r).update(conclusion=1), "EVIDENCE_INCOMPLETE"),
    (
        "label name number",
        lambda r: r["labels"]["items"].append({"name": 7}),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "label name empty",
        lambda r: r["labels"]["items"].append({"name": ""}),
        "EVIDENCE_INCOMPLETE",
    ),
    (
        "reviewer id string",
        lambda r: r["reviews"]["items"].append({"reviewer_id": "4004", "state": "APPROVED"}),
        "EVIDENCE_INCOMPLETE",
    ),
    ("additions bool", lambda r: _file(r).update(additions=True), "FILES_INCOMPLETE"),
    ("binary string", lambda r: _file(r).update(binary="no"), "FILES_INCOMPLETE"),
    (
        "fence flag string",
        lambda r: _file(r).update(touches_code_fence="false"),
        "FILES_INCOMPLETE",
    ),
    ("previous_path number", lambda r: _file(r).update(previous_path=3), "FILES_INCOMPLETE"),
    ("renamed without old path", lambda r: _file(r).update(status="renamed"), "FILES_INCOMPLETE"),
    ("copied without old path", lambda r: _file(r).update(status="copied"), "FILES_INCOMPLETE"),
    (
        "dot-dot escape",
        lambda r: _file(r).update(path="docs/design/../../scripts/validation/notes.md"),
        "FILES_INCOMPLETE",
    ),
    ("dot segment", lambda r: _file(r).update(path="docs/design/./x.md"), "FILES_INCOMPLETE"),
    ("empty segment", lambda r: _file(r).update(path="docs/design//x.md"), "FILES_INCOMPLETE"),
    ("leading slash", lambda r: _file(r).update(path="/docs/design/x.md"), "FILES_INCOMPLETE"),
    ("backslash", lambda r: _file(r).update(path="docs\\design\\x.md"), "FILES_INCOMPLETE"),
    (
        "old path escapes",
        lambda r: _file(r).update(status="renamed", previous_path="docs/../.github/CODEOWNERS"),
        "FILES_INCOMPLETE",
    ),
]


@pytest.mark.parametrize(
    ("name", "mutate", "reason"), TYPE_AND_PATH_CASES, ids=[c[0] for c in TYPE_AND_PATH_CASES]
)
def test_malformed_evidence_holds(name: str, mutate, reason: str) -> None:
    raw = golden()
    mutate(raw)
    decision = run(raw)
    assert decision.verdict == "HOLD"
    assert reason in decision.reasons


def test_null_optional_fields_are_not_malformed() -> None:
    raw = golden()
    _file(raw)["previous_path"] = None
    _required(raw)["app_id"] = None
    assert run(raw).verdict == "WOULD_APPROVE"


def test_empty_required_checks_hold() -> None:
    raw = golden()
    raw["checks"]["required"]["items"] = []
    assert "REQUIRED_CHECKS_EMPTY" in run(raw).reasons
