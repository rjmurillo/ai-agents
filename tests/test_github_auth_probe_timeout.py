"""A viewer probe timeout never rules out a local credential fault (issue #7886)."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from scripts.github_core.api import (
    GhAuthResult,
    GhAuthStatus,
    assert_gh_authenticated,
    check_gh_auth,
    describe_gh_auth_failure,
)
from tests.gh_auth_refusal_fixtures import (
    BAD_CREDENTIALS,
    PROXY_REST_403,
    REST_403_QUOTA,
    REST_503,
    completed,
)

_FALSE_CLAIM = "not an authentication failure"
_TOKEN = "ghp_" + "A" * 36


def _timeout() -> subprocess.TimeoutExpired:
    return subprocess.TimeoutExpired(cmd="gh", timeout=10)


def _check(*calls) -> tuple[GhAuthResult, list]:
    with patch("subprocess.run", side_effect=list(calls)) as run:
        result = check_gh_auth()
    return result, run.call_args_list


class TestLocalCredentialHang:
    @pytest.mark.parametrize("auth_status", [_timeout(), completed(stderr=BAD_CREDENTIALS, rc=1)])
    def test_hanging_token_lookup_gives_the_local_remedy(self, auth_status):
        result, calls = _check(auth_status, _timeout(), _timeout())

        assert result.status is GhAuthStatus.CREDENTIAL_HANG
        assert calls[-1].args[0] == ["gh", "auth", "token"]
        message, code, error_type = describe_gh_auth_failure(result)
        assert (code, error_type) == (4, "AuthError")
        assert "gh auth login" in message
        assert "credential store" in message
        assert _FALSE_CLAIM not in message
        assert "temporarily unavailable" not in message

    def test_the_token_lookup_is_bounded(self):
        _, calls = _check(_timeout(), _timeout(), _timeout())
        assert 0 < calls[-1].kwargs["timeout"] <= 10

    def test_assert_exits_4(self, capsys):
        with patch("subprocess.run", side_effect=[_timeout(), _timeout(), _timeout()]):
            with pytest.raises(SystemExit) as exc:
                assert_gh_authenticated()
        assert exc.value.code == 4
        assert "local gh credential lookup hung" in capsys.readouterr().err


class TestUnexplainedTimeout:
    def test_fast_token_lookup_says_the_cause_is_unknown(self):
        result, _ = _check(_timeout(), _timeout(), completed(stdout=_TOKEN))

        assert result.status is GhAuthStatus.PROBE_TIMEOUT
        message, code, error_type = describe_gh_auth_failure(result)
        assert (code, error_type) == (3, "ApiError")
        assert "cause is unknown" in message
        assert "Retry" in message
        assert _FALSE_CLAIM not in message

    def test_the_token_never_reaches_the_result_or_the_log(self, caplog):
        with caplog.at_level("DEBUG"):
            result, _ = _check(_timeout(), _timeout(), completed(stdout=_TOKEN))
        assert _TOKEN not in result.detail
        assert _TOKEN not in describe_gh_auth_failure(result)[0]
        assert _TOKEN not in caplog.text

    def test_a_missing_token_is_named_but_the_cause_stays_unknown(self):
        result, _ = _check(_timeout(), _timeout(), completed(stderr="no oauth token found", rc=1))
        assert result.status is GhAuthStatus.PROBE_TIMEOUT
        assert "returned no token" in result.detail

    def test_gh_removed_before_the_token_lookup(self):
        result, _ = _check(_timeout(), _timeout(), FileNotFoundError())
        assert result.status is GhAuthStatus.MISSING_GH


class TestOtherVerdictsAreUnchanged:
    def test_an_observed_503_keeps_the_transient_message(self):
        result, calls = _check(completed(stderr=REST_503, rc=1), completed(stderr=REST_503, rc=1))
        assert result.status is GhAuthStatus.TRANSIENT_ERROR
        assert len(calls) == 2
        assert _FALSE_CLAIM in describe_gh_auth_failure(result)[0]

    @pytest.mark.parametrize("token_lookup", [completed(stdout=_TOKEN), _timeout()])
    @pytest.mark.parametrize(
        ("rest_body", "status"),
        [
            (REST_503, GhAuthStatus.TRANSIENT_ERROR),
            ("HTTP 504: Gateway Timeout", GhAuthStatus.TRANSIENT_ERROR),
            (REST_403_QUOTA, GhAuthStatus.RATE_LIMITED),
        ],
    )
    def test_a_cause_rest_already_named_outranks_the_timeout(self, rest_body, status, token_lookup):
        result, _ = _check(completed(stderr=rest_body, rc=1), _timeout(), token_lookup)
        assert result.status is status

    def test_a_rest_timeout_message_is_not_a_known_cause(self):
        body = "X Timeout trying to log in to github.com account octocat (keyring)"
        result, _ = _check(completed(stderr=body, rc=1), _timeout(), completed(stdout=_TOKEN))
        assert result.status is GhAuthStatus.PROBE_TIMEOUT

    @pytest.mark.parametrize("token_lookup", [completed(stdout=_TOKEN), _timeout()])
    def test_a_session_denial_outranks_the_timeout(self, token_lookup):
        result, _ = _check(completed(stderr=PROXY_REST_403, rc=1), _timeout(), token_lookup)
        assert result.status is GhAuthStatus.TRANSPORT_BLOCKED

    def test_a_rest_timeout_with_working_graphql_needs_no_token_lookup(self):
        result, calls = _check(_timeout(), completed())
        assert result.status is GhAuthStatus.AUTHENTICATED
        assert len(calls) == 2
