"""A viewer probe timeout never rules out a local credential fault (issue #7886)."""

from __future__ import annotations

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
    timed_out,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

_FALSE_CLAIM = "not an authentication failure"
_TOKEN = "ghp_" + "A" * 36
_REST_TIMEOUT = "X Timeout trying to log in to github.com account octocat (keyring)"
_MAX_LOOKUP_SECONDS = 10
_EXIT_EXTERNAL = 3
_EXIT_AUTH = 4

_FAST_LOOKUP = completed(stdout=_TOKEN)


def _preflight(*calls) -> tuple[GhAuthResult, list]:
    """Run the preflight with one scripted outcome per gh call.

    Returns:
        The verdict and the gh calls the preflight made.
    """
    with patch("subprocess.run", side_effect=list(calls)) as run:
        result = check_gh_auth()
    return result, run.call_args_list


@pytest.mark.parametrize("auth_status", [timed_out(), completed(stderr=BAD_CREDENTIALS, rc=1)])
def test_hanging_token_lookup_gives_the_local_remedy(auth_status):
    result, calls = _preflight(auth_status, timed_out(), timed_out())

    verify_equal(result.status, GhAuthStatus.CREDENTIAL_HANG)
    verify_equal(calls[-1].args[0], ["gh", "auth", "token"])
    message, code, error_type = describe_gh_auth_failure(result)
    verify_equal((code, error_type), (_EXIT_AUTH, "AuthError"))
    verify("gh auth login" in message, message)
    verify("credential store" in message, message)
    verify(_FALSE_CLAIM not in message, message)
    verify("temporarily unavailable" not in message, message)


def test_the_token_lookup_is_bounded():
    _, calls = _preflight(timed_out(), timed_out(), timed_out())
    verify(0 < calls[-1].kwargs["timeout"] <= _MAX_LOOKUP_SECONDS)


def test_a_hang_exits_4_through_the_shared_assertion(capsys):
    hangs = [timed_out(), timed_out(), timed_out()]
    with patch("subprocess.run", side_effect=hangs), pytest.raises(SystemExit) as exc:
        assert_gh_authenticated()
    verify_equal(exc.value.code, _EXIT_AUTH)
    verify("local gh credential lookup hung" in capsys.readouterr().err)


def test_fast_token_lookup_says_the_cause_is_unknown():
    result, _ = _preflight(timed_out(), timed_out(), _FAST_LOOKUP)

    verify_equal(result.status, GhAuthStatus.PROBE_TIMEOUT)
    message, code, error_type = describe_gh_auth_failure(result)
    verify_equal((code, error_type), (_EXIT_EXTERNAL, "ApiError"))
    verify("cause is unknown" in message, message)
    verify("Retry" in message, message)
    verify(_FALSE_CLAIM not in message, message)


def test_the_token_never_reaches_the_result_or_the_log(caplog):
    with caplog.at_level("DEBUG"):
        result, _ = _preflight(timed_out(), timed_out(), _FAST_LOOKUP)
    verify(_TOKEN not in result.detail)
    verify(_TOKEN not in describe_gh_auth_failure(result)[0])
    verify(_TOKEN not in caplog.text)


def test_a_missing_token_is_named_but_the_cause_stays_unknown():
    no_token = completed(stderr="no oauth token found", rc=1)
    result, _ = _preflight(timed_out(), timed_out(), no_token)
    verify_equal(result.status, GhAuthStatus.PROBE_TIMEOUT)
    verify("returned no token" in result.detail, result.detail)


def test_gh_removed_before_the_token_lookup():
    result, _ = _preflight(timed_out(), timed_out(), FileNotFoundError())
    verify_equal(result.status, GhAuthStatus.MISSING_GH)


def test_an_observed_503_keeps_the_transient_message():
    outage = completed(stderr=REST_503, rc=1)
    result, calls = _preflight(outage, outage)
    verify_equal(result.status, GhAuthStatus.TRANSIENT_ERROR)
    verify_equal([call.args[0][1] for call in calls], ["auth", "api"])
    verify(_FALSE_CLAIM in describe_gh_auth_failure(result)[0])


@pytest.mark.parametrize(
    ("rest_body", "status"),
    [
        (REST_503, GhAuthStatus.TRANSIENT_ERROR),
        ("HTTP 504: Gateway Timeout", GhAuthStatus.TRANSIENT_ERROR),
        (REST_403_QUOTA, GhAuthStatus.RATE_LIMITED),
    ],
)
def test_a_cause_rest_already_named_outranks_the_timeout(rest_body, status):
    result, _ = _preflight(completed(stderr=rest_body, rc=1), timed_out(), _FAST_LOOKUP)
    verify_equal(result.status, status)


@pytest.mark.parametrize("rest_body", [REST_503, REST_403_QUOTA])
def test_a_local_hang_outranks_a_cause_rest_named(rest_body):
    result, _ = _preflight(completed(stderr=rest_body, rc=1), timed_out(), timed_out())
    verify_equal(result.status, GhAuthStatus.CREDENTIAL_HANG)
    message = describe_gh_auth_failure(result)[0]
    verify(_FALSE_CLAIM not in message, message)


@pytest.mark.parametrize("token_lookup", [_FAST_LOOKUP, timed_out()])
def test_a_session_denial_outranks_the_timeout(token_lookup):
    result, _ = _preflight(completed(stderr=PROXY_REST_403, rc=1), timed_out(), token_lookup)
    verify_equal(result.status, GhAuthStatus.TRANSPORT_BLOCKED)


def test_a_rest_timeout_message_is_not_a_known_cause():
    result, _ = _preflight(completed(stderr=_REST_TIMEOUT, rc=1), timed_out(), _FAST_LOOKUP)
    verify_equal(result.status, GhAuthStatus.PROBE_TIMEOUT)


def test_a_rest_timeout_with_working_graphql_needs_no_token_lookup():
    result, calls = _preflight(timed_out(), completed())
    verify_equal(result.status, GhAuthStatus.AUTHENTICATED)
    verify_equal([call.args[0][1] for call in calls], ["auth", "api"])
