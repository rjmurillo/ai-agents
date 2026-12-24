"""Tests for close_issue.py --duplicate-of (issue #8277).

Every test runs ``main`` against a small fake GitHub that answers ``gh`` calls
by their arguments, so a test asserts the recorded state and not a call order.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo

_SCRIPT = (
    Path(__file__).resolve().parents[3]
    / ".claude"
    / "skills"
    / "github"
    / "scripts"
    / "issue"
    / "close_issue.py"
)
_MODULE_NAME = "close_issue_duplicate_under_test"

pytestmark = pytest.mark.usefixtures("stub_git_probes")


def _load():
    spec = importlib.util.spec_from_file_location(_MODULE_NAME, _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


close_issue = _load()


def _reply(payload: object) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 0, stdout=json.dumps(payload), stderr="")


def _refusal(stderr: str) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 1, stdout="", stderr=stderr)


class FakeGitHub:
    """Holds issues 50 and 40 in o/r, issue 7 in x/y, and pull request 60 in o/r."""

    def __init__(self, state: str = "OPEN", duplicate_of: str = "") -> None:
        self.state = state
        self.duplicate_of = duplicate_of
        self.comments: list[str] = []
        self.issue_ids = {"o/r#50": "ID50", "o/r#40": "ID40", "x/y#7": "ID7"}
        self.records_link = True
        self.mutation_refusal = ""
        self.lookup_refusal = ""
        self.mutation_times_out = False
        self.mutations: list[str] = []
        self.plain_closes = 0

    def run(self, argv, **kwargs):
        if argv[:3] == ["gh", "issue", "view"]:
            return _reply({"state": self.state})
        if argv[:3] == ["gh", "issue", "close"]:
            self.plain_closes += 1
            self.state = "CLOSED"
            return _reply({})
        if argv[:3] == ["gh", "api", "graphql"]:
            return self._graphql(argv)
        if "comments" in argv[2] and "POST" in argv:
            self.comments.append(json.loads(kwargs["input"])["body"])
            return _reply({})
        if "comments" in argv[2]:
            return _reply([[{"body": body} for body in self.comments]])
        raise AssertionError(f"unexpected call: {argv}")

    def _graphql(self, argv):
        fields = dict(arg.split("=", 1) for arg in argv if "=" in arg)
        query = fields["query"]
        if "mutation" in query:
            return self._mutate(query, fields)
        if self.lookup_refusal:
            return _refusal(self.lookup_refusal)
        # GitHub ignores case in owner and repository names.
        label = f"{fields['owner']}/{fields['repo']}#{fields['number']}".lower()
        if "issueOrPullRequest" in query:
            if label == "o/r#60":
                return self._repository({"issueOrPullRequest": {"__typename": "PullRequest"}})
            if label not in self.issue_ids:
                return _refusal("gh: Could not resolve to an issue or pull request")
            node = {"__typename": "Issue", "id": self.issue_ids[label], "parent": None}
            return self._repository({"issueOrPullRequest": node})
        if label not in self.issue_ids:
            return _refusal("gh: Could not resolve to an Issue")
        return self._repository({"issue": {"id": self.issue_ids[label], **self._link()}})

    @staticmethod
    def _repository(node):
        return _reply({"data": {"repository": node}})

    def _link(self):
        if not self.duplicate_of:
            return {"duplicateOf": None}
        name, number = self.duplicate_of.split("#")
        return {"duplicateOf": {"number": int(number), "repository": {"nameWithOwner": name}}}

    def _mutate(self, query, fields):
        assert "closeIssue" in query
        assert "stateReason: DUPLICATE" in query
        assert fields["issue"] == "ID50"
        self.mutations.append(fields["duplicateOf"])
        if self.mutation_times_out:
            raise subprocess.TimeoutExpired("gh", 30)
        if self.mutation_refusal:
            return _refusal(self.mutation_refusal)
        self.state = "CLOSED"
        if self.records_link:
            by_id = {node_id: label for label, node_id in self.issue_ids.items()}
            self.duplicate_of = by_id[fields["duplicateOf"]]
        return _reply({"data": {"closeIssue": {"issue": {"state": self.state, **self._link()}}}})


def _run(github: FakeGitHub, capsys, *argv: str):
    """Run main on issue 50; return its exit code and JSON envelope."""
    with (
        patch.object(close_issue, "assert_gh_authenticated"),
        patch.object(close_issue, "resolve_repo_params", return_value=RepoInfo("o", "r")),
        patch("subprocess.run", side_effect=github.run),
    ):
        try:
            code = close_issue.main(["--issue", "50", "--output-format", "json", *argv])
        except SystemExit as exc:
            code = exc.code
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(
    ("target", "recorded"),
    [("40", "o/r#40"), ("#40", "o/r#40"), ("O/R#40", "o/r#40"), ("x/y#7", "x/y#7")],
)
def test_open_issue_closes_with_the_link_recorded(capsys, target, recorded):
    github = FakeGitHub()

    code, envelope = _run(github, capsys, "--duplicate-of", target)

    assert code == 0
    assert (github.state, github.duplicate_of, github.plain_closes) == ("CLOSED", recorded, 0)
    data = envelope["Data"]
    assert data["action"] == "closed"
    assert data["reason"] == "duplicate"
    assert data["duplicateOf"].lower() == recorded
    assert data["previousDuplicateOf"] is None


def test_open_issue_posts_the_comment(capsys):
    github = FakeGitHub()

    code, envelope = _run(github, capsys, "--duplicate-of", "40", "--comment", "Same bug")

    assert code == 0
    assert github.comments == ["Same bug"]
    assert envelope["Data"]["commented"] is True


def test_closed_issue_without_the_link_is_marked(capsys):
    """The #7905 case: closed as not planned, with no link recorded."""
    github = FakeGitHub(state="CLOSED")

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 0
    assert github.duplicate_of == "o/r#40"
    assert envelope["Data"]["action"] == "marked_duplicate"


def test_closed_issue_with_another_link_reports_the_old_one(capsys):
    github = FakeGitHub(state="CLOSED", duplicate_of="x/y#7")

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 0
    assert github.duplicate_of == "o/r#40"
    assert envelope["Data"]["previousDuplicateOf"] == "x/y#7"


@pytest.mark.parametrize("existing", [[], ["Same bug"]])
def test_marking_a_closed_issue_leaves_exactly_one_comment(capsys, existing):
    github = FakeGitHub(state="CLOSED")
    github.comments = list(existing)

    code, envelope = _run(github, capsys, "--duplicate-of", "40", "--comment", "Same bug")

    assert code == 0
    assert github.comments == ["Same bug"]
    assert envelope["Data"]["commented"] is (not existing)


def test_closed_issue_with_the_link_changes_nothing(capsys):
    github = FakeGitHub(state="CLOSED", duplicate_of="O/R#40")

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 0
    assert github.mutations == []
    assert envelope["Data"]["action"] == "already_closed"
    assert envelope["Data"]["reason"] == "duplicate"


@pytest.mark.parametrize(
    ("state", "action"), [("OPEN", "would_close"), ("CLOSED", "would_mark_duplicate")]
)
def test_dry_run_reports_the_plan_and_writes_nothing(capsys, state, action):
    github = FakeGitHub(state=state)

    code, envelope = _run(
        github, capsys, "--duplicate-of", "40", "--comment", "Same bug", "--dry-run"
    )

    assert code == 0
    assert (github.state, github.duplicate_of) == (state, "")
    assert (github.mutations, github.comments) == ([], [])
    data = envelope["Data"]
    assert data["action"] == action
    assert data["dryRun"] is True
    assert data["wouldComment"] is True
    assert data["duplicateOf"] == "o/r#40"


@pytest.mark.parametrize(
    ("target", "code", "error_type"),
    [
        ("50", 1, "InvalidParams"),
        ("o/r#50", 1, "InvalidParams"),
        ("60", 1, "InvalidParams"),
        ("0", 1, "InvalidParams"),
        ("", 1, "InvalidParams"),
        ("not-an-issue", 1, "InvalidParams"),
        ("999", 3, "NotFound"),
    ],
)
@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
def test_bad_target_is_refused_and_the_issue_stays_open(capsys, target, code, error_type, dry_run):
    github = FakeGitHub()

    actual, envelope = _run(github, capsys, "--duplicate-of", target, *dry_run)

    assert actual == code
    assert envelope["Error"]["Type"] == error_type
    assert (github.state, github.mutations) == ("OPEN", [])


def test_pull_request_number_as_the_issue_exits_3(capsys):
    """``gh issue view`` answers for a pull request; the issue query does not."""
    github = FakeGitHub()
    del github.issue_ids["o/r#50"]

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 3
    assert envelope["Error"]["Type"] == "NotFound"
    assert github.mutations == []


@pytest.mark.parametrize(
    ("stderr", "code"),
    [("gh: Something broke", 3), ("gh: Bad credentials (HTTP 401)", 4)],
)
@pytest.mark.parametrize("step", ["lookup_refusal", "mutation_refusal"])
def test_refused_call_fails_and_posts_no_comment(capsys, stderr, code, step):
    github = FakeGitHub()
    setattr(github, step, stderr)

    actual, envelope = _run(github, capsys, "--duplicate-of", "40", "--comment", "Same bug")

    assert actual == code
    assert envelope["Success"] is False
    assert github.comments == []


def test_missing_issue_data_exits_3(capsys):
    github = FakeGitHub()
    github._repository = lambda node: _reply({"data": {"repository": None}})

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 3
    assert envelope["Error"]["Type"] == "ApiError"


def test_mutation_timeout_exits_3(capsys):
    github = FakeGitHub()
    github.mutation_times_out = True

    code, envelope = _run(github, capsys, "--duplicate-of", "40")

    assert code == 3
    assert envelope["Error"]["Type"] == "ApiError"


def test_link_that_github_did_not_record_is_not_reported_as_success(capsys):
    github = FakeGitHub()
    github.records_link = False

    code, envelope = _run(github, capsys, "--duplicate-of", "40", "--comment", "Same bug")

    assert code == 3
    assert "did not record the duplicate link" in envelope["Error"]["Message"]
    assert github.comments == []


def test_bad_claim_still_blocks_a_duplicate_close(capsys):
    github = FakeGitHub()
    result = close_issue.VerificationResult(failures=("cited PR #60 is not merged",))

    with patch.object(close_issue, "verify_claims", return_value=result):
        code, envelope = _run(
            github, capsys, "--duplicate-of", "40", "--verify-claims", "--comment", "See PR #60"
        )

    assert code == 1
    assert envelope["Error"]["Type"] == "VerificationFailed"
    assert github.mutations == []


def test_reason_and_duplicate_of_together_exit_2():
    result = subprocess.run(
        [sys.executable, str(_SCRIPT), "--issue", "50", "--reason", "completed"]
        + ["--duplicate-of", "40"],
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )

    assert result.returncode == 2
    assert "not allowed with argument" in result.stderr


def test_plain_close_sends_no_graphql_and_adds_no_duplicate_keys(capsys):
    github = FakeGitHub()

    code, envelope = _run(github, capsys, "--reason", "not planned")

    assert code == 0
    assert (github.plain_closes, github.mutations) == (1, [])
    assert envelope["Data"]["reason"] == "not planned"
    assert "duplicateOf" not in envelope["Data"]
